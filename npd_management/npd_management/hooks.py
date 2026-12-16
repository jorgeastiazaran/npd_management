# -*- coding: utf-8 -*-
from . import __version__ as app_version

app_name = "npd_management"
app_title = "NPD Management"
app_publisher = "Jorge"
app_description = "NPD Management App for Tecnofood"
app_icon = "octicon octicon-file-directory"
app_color = "grey"
app_email = "tecnofoodmx@gmail.com"
app_license = "MIT"

# ─── Fixtures ────────────────────────────────────────────────────────────────
# These records are exported to npd_management/fixtures/ and auto-imported
# on `bench migrate` and `bench install-app`. This ensures Client Scripts,
# Naming Series, and any other config travels with the app to production.
fixtures = [
    {
        "doctype": "Property Setter",
        "filters": [["doc_type", "like", "NPD%"]]
    },
]

# ─── Hooks ───────────────────────────────────────────────────────────────────

# after_install: runs once when the app is first installed on a new site
after_install = "npd_management.setup.install.after_install"
# after_migrate: runs after bench migrate on existing sites
after_migrate = "npd_management.setup.install.after_migrate"
# before_uninstall: runs before the app is removed — cleans up Custom Fields
before_uninstall = "npd_management.setup.install.before_uninstall"

doc_events = {
    "Item": {
        "after_insert": "npd_management.api.npd_utils.link_promoted_item"
    },
    "BOM": {
        "validate": "npd_management.bom_nutrition.calculate",
        "on_submit": "npd_management.bom_nutrition.on_submit",
        "after_insert": "npd_management.api.npd_utils.link_promoted_bom",
    },
    "Supplier": {
        "after_insert": "npd_management.api.npd_utils.link_promoted_supplier",
    },
    "Supplier Quotation": {
        "after_insert": "npd_management.api.npd_utils.link_promoted_supplier_quotation",
    },
    "Quotation": {
        "after_insert": "npd_management.api.npd_utils.link_promoted_quotation",
    },
    "Quality Inspection Template": {
        "after_insert": "npd_management.api.npd_utils.link_promoted_qi_template",
    },
    # Live sync: replicate Item schema changes (custom fields added/edited/removed)
    # into NPD Item. on_update also fires after insert, so it covers both.
    # after_delete (not on_trash): the Custom Field row must already be gone when
    # the sync re-reads Item metadata.
    "Custom Field": {
        "on_update": "npd_management.setup.sync_npd_item.on_custom_field_change",
        "after_delete": "npd_management.setup.sync_npd_item.on_custom_field_change",
    },
}

app_include_js = [
    "/assets/npd_management/js/bom_nutrition.js",
    "/assets/npd_management/js/npd_promotion.js",
]

override_doctype_dashboards = {
    "Item": "npd_management.item_dashboard.get_data"
}

doctype_js = {
    "Item": "public/js/item.js"
}
