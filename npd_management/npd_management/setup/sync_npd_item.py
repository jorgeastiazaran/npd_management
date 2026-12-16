# -*- coding: utf-8 -*-
"""
sync_npd_item.py — Dynamic replication engine for NPD Item from the local Item DocType.

This module inspects the live metadata of 'Item' on the instance where npd_management
is installed (including all standard fields, custom fields, sections, and column breaks),
applies the required NPD-specific overrides and additions, and updates 'NPD Item' so
that it reflects the exact layout and schema of the instance.
"""
import os
import frappe

# Fields from Item that must NEVER be copied into NPD Item
_EXCLUDE_FROM_NPD_ITEM = frozenset({
    "custom_npd_reference",  # Reverse reference on Item pointing to NPD Item
})

# System metadata keys that must not be part of DocField dicts
_SYSTEM_META_KEYS = frozenset({
    "name", "creation", "modified", "modified_by", "owner",
    "parent", "parenttype", "parentfield", "doctype", "idx",
    "docstatus", "_seen", "_user_tags", "_comments", "_assign", "_liked_by",
})

# Standard DocField properties to retain when copying field definitions
_DOCFIELD_PROPERTIES = [
    "fieldname", "label", "fieldtype", "options", "reqd", "hidden",
    "read_only", "default", "depends_on", "description", "in_list_view",
    "in_standard_filter", "in_global_search", "in_preview", "bold",
    "no_copy", "allow_in_quick_entry", "translatable", "fetch_from",
    "fetch_if_empty", "collapsible", "collapsible_depends_on",
    "mandatory_depends_on", "read_only_depends_on", "unique", "columns",
    "precision", "length", "width", "permlevel", "ignore_user_permissions",
    "allow_on_submit", "report_hide", "remember_last_selected_value",
    "hide_border", "ignore_xss_filter", "in_filter", "hide_seconds",
    "hide_days", "print_hide", "print_hide_if_no_value", "print_width",
    "set_only_once",
]

NPD_NAMING_SERIES = "NPD-PT-.####\nNPD-MP-.####\nNPD-EMB-.####"


def get_replicated_item_fields():
    """
    Reads the complete live metadata of 'Item' on the current instance
    and produces a clean list of DocField definitions for 'NPD Item',
    incorporating NPD-specific overrides and additional sections.
    """
    if not frappe.db.exists("DocType", "Item"):
        return []

    item_meta = frappe.get_meta("Item")
    fields = []
    seen_fieldnames = set()

    has_naming_series = False
    has_npdi_nutrition = False

    for df in item_meta.fields:
        fname = df.fieldname
        if not fname or fname in _EXCLUDE_FROM_NPD_ITEM or fname in seen_fieldnames:
            continue

        field_dict = {"doctype": "DocField"}
        for prop in _DOCFIELD_PROPERTIES:
            val = getattr(df, prop, None)
            if val is not None and val != "":
                field_dict[prop] = val

        # Ensure permlevel is 0 for consistent form visibility
        field_dict["permlevel"] = 0

        # 1. Naming Series override
        if fname == "naming_series":
            has_naming_series = True
            opts = field_dict.get("options") or ""
            if "NPD-" not in opts:
                field_dict["options"] = NPD_NAMING_SERIES
            field_dict["reqd"] = 0
            field_dict["set_only_once"] = 1
            field_dict["hidden"] = 0

        # 2. Item Code override: non-mandatory on creation, populated on insert
        elif fname == "item_code":
            field_dict["reqd"] = 0
            field_dict["no_copy"] = 1
            field_dict["unique"] = 0

        # 3. Link remapping: variant_of -> NPD Item
        elif fname == "variant_of":
            field_dict["options"] = "NPD Item"

        # Check for nutrition section
        elif fname == "npdi_section_nutrition":
            has_npdi_nutrition = True

        fields.append(field_dict)
        seen_fieldnames.add(fname)

    # If naming_series did not exist on Item, insert it at the top
    if not has_naming_series:
        ns_field = {
            "doctype": "DocField",
            "fieldname": "naming_series",
            "fieldtype": "Select",
            "label": "Series",
            "options": NPD_NAMING_SERIES,
            "reqd": 0,
            "set_only_once": 1,
            "hidden": 0,
            "permlevel": 0,
        }
        inserted = False
        for i, f in enumerate(fields):
            if f.get("fieldname") in ("name_and_description_section", "item_code"):
                fields.insert(i, ns_field)
                inserted = True
                break
        if not inserted:
            fields.insert(0, ns_field)
        seen_fieldnames.add("naming_series")

    # If npdi_section_nutrition does not exist on Item, insert the nutritional profile section
    if not has_npdi_nutrition:
        nutrition_fields = [
            {
                "doctype": "DocField",
                "fieldname": "npdi_section_nutrition",
                "fieldtype": "Section Break",
                "label": "Nutritional Information (NPD)",
                "collapsible": 1,
                "collapsible_depends_on": "eval:doc.npdi_default_nutritional_profile",
                "permlevel": 0,
            },
            {
                "doctype": "DocField",
                "fieldname": "npdi_default_nutritional_profile",
                "fieldtype": "Link",
                "label": "Active Nutritional Profile",
                "options": "Nutritional Profile",
                "no_copy": 1,
                "read_only": 1,
                "description": "The default NPD Nutritional Profile for this item. Set automatically when a profile is marked as default.",
                "permlevel": 0,
            },
            {
                "doctype": "DocField",
                "fieldname": "npdi_include_in_nutrient_calc",
                "fieldtype": "Check",
                "label": "Include in Nutrient Calculation",
                "default": "1",
                "description": "If unchecked, this item will not contribute to nutritional rollup in BOM calculations.",
                "permlevel": 0,
            },
            {
                "doctype": "DocField",
                "fieldname": "npdi_nutrition_per_100g_kcal",
                "fieldtype": "Float",
                "label": "Energy (kcal / 100g)",
                "no_copy": 1,
                "read_only": 1,
                "description": "Summary field: kcal per 100g from the active nutritional profile.",
                "permlevel": 0,
            },
        ]
        target_idx = len(fields)
        for i, f in enumerate(fields):
            if f.get("fieldname") in ("sb_barcodes", "inventory_section", "description"):
                target_idx = i + 1
        for offset, nf in enumerate(nutrition_fields):
            if nf["fieldname"] not in seen_fieldnames:
                fields.insert(target_idx + offset, nf)
                seen_fieldnames.add(nf["fieldname"])

    # Ensure NPD Status section exists at the very end of the form
    status_fields = [
        {
            "doctype": "DocField",
            "fieldname": "npd_section_break",
            "fieldtype": "Section Break",
            "label": "NPD Status",
            "permlevel": 0,
        },
        {
            "doctype": "DocField",
            "fieldname": "is_promoted",
            "fieldtype": "Check",
            "label": "Promoted to Item",
            "default": "0",
            "read_only": 1,
            "no_copy": 1,
            "permlevel": 0,
        },
        {
            "doctype": "DocField",
            "fieldname": "linked_item",
            "fieldtype": "Link",
            "label": "Linked Item",
            "options": "Item",
            "read_only": 1,
            "no_copy": 1,
            "permlevel": 0,
        },
    ]
    for sf in status_fields:
        if sf["fieldname"] not in seen_fieldnames:
            fields.append(sf)
            seen_fieldnames.add(sf["fieldname"])

    # Number indices sequentially
    for i, f in enumerate(fields, 1):
        f["idx"] = i

    return fields


def sync_npd_item_schema():
    """
    Synchronizes the 'NPD Item' DocType with the live 'Item' DocType of the current instance.
    - Replicates standard & custom fields, sections, and column breaks
    - Updates DocType definition in database (save() also syncs the physical
      MariaDB schema via DocType.on_update -> frappe.db.updatedb)
    - Updates npd_item.json on disk only in developer_mode (keeps production git checkouts clean)
    - Clears cache
    """
    if getattr(frappe.flags, "in_npd_schema_sync", False):
        return 0
    if not frappe.db.exists("DocType", "NPD Item") or not frappe.db.exists("DocType", "Item"):
        return 0

    fields = get_replicated_item_fields()
    if not fields:
        return 0

    frappe.flags.in_npd_schema_sync = True
    try:
        npd_doctype = frappe.get_doc("DocType", "NPD Item")
        npd_doctype.autoname = "naming_series:"
        npd_doctype.fields = []

        for f in fields:
            npd_doctype.append("fields", f)

        # Save DocType with in_patch=True to bypass developer_mode lock on production instances
        was_in_patch = getattr(frappe.flags, "in_patch", False)
        frappe.flags.in_patch = True
        try:
            npd_doctype.save(ignore_permissions=True)
        finally:
            frappe.flags.in_patch = was_in_patch

        # Safely update JSON file on disk only on developer instances; on production
        # the database is the source of truth and the app checkout must stay clean
        # for automatic git updates.
        if frappe.conf.developer_mode:
            _update_json_file(npd_doctype)

        frappe.clear_cache(doctype="NPD Item")
        # Let Frappe manage the transaction inside install/migrate hooks
        if not (frappe.flags.in_install or frappe.flags.in_migrate):
            frappe.db.commit()
    finally:
        frappe.flags.in_npd_schema_sync = False
    frappe.logger().info(f"npd_management: Successfully synced NPD Item schema with {len(fields)} fields.")
    return len(fields)


def _update_json_file(npd_doctype):
    """Safely updates npd_item.json on disk (developer_mode only).

    Serializes fully in memory first (frappe.as_json handles datetime/Decimal)
    and writes atomically via temp file + rename, so a failure can never leave
    a truncated/corrupt json behind.
    """
    try:
        json_path = frappe.get_app_path(
            "npd_management", "npd_management", "doctype", "npd_item", "npd_item.json"
        )
        if not (os.path.exists(json_path) and os.access(json_path, os.W_OK)):
            return
        doc_dict = npd_doctype.as_dict(no_nulls=True)
        # Keep name/creation/modified/owner: import_file_by_path requires them
        for k in ["docstatus", "__islocal"]:
            doc_dict.pop(k, None)
        # Strip row metadata from every child table (fields, permissions, ...)
        for rows in doc_dict.values():
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict):
                        for k in ["name", "creation", "modified", "modified_by", "owner",
                                  "docstatus", "parent", "parentfield", "parenttype", "idx"]:
                            row.pop(k, None)
        # Reconstruct field_order list
        doc_dict["field_order"] = [f["fieldname"] for f in doc_dict.get("fields", []) if f.get("fieldname")]
        payload = frappe.as_json(doc_dict)
        tmp_path = json_path + ".tmp"
        with open(tmp_path, "w") as f:
            f.write(payload)
        os.replace(tmp_path, json_path)
    except Exception:
        frappe.log_error(frappe.get_traceback(), "NPD Item json export failed")


@frappe.whitelist()
def sync_schema_from_item():
    """
    Whitelisted entry point for Desk UI button.
    Allowed for System Managers, NPD Managers, or Administrators.
    """
    user_roles = frappe.get_roles(frappe.session.user)
    allowed_roles = {"System Manager", "NPD Manager", "Administrator"}
    if not (allowed_roles & set(user_roles)):
        frappe.throw("Only System Managers or NPD Managers can synchronize the schema.")

    count = sync_npd_item_schema()
    return f"NPD Item schema successfully replicated from Item ({count} fields synchronized)."


def on_custom_field_change(doc, method=None):
    """
    doc_events hook (Custom Field on_update / after_delete): keeps NPD Item in sync
    whenever custom fields on Item are added, edited, or removed on this instance.
    Skipped during app install/migrate (after_install/after_migrate sync explicitly)
    and while a sync is already running, to avoid recursive or redundant syncs.
    Failures are logged, never raised: they must not block the Custom Field save.
    """
    if doc.dt != "Item":
        return
    if (getattr(frappe.flags, "in_npd_schema_sync", False)
            or frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch):
        return
    try:
        sync_npd_item_schema()
    except Exception:
        frappe.log_error(frappe.get_traceback(), "NPD Item schema sync failed")
