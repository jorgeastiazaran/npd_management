frappe.ui.form.on("NPD Item", {
    refresh: function(frm) {
        if (frm.doc.__islocal) {
            // New doc: show series picker, hide item_code (server fills it via before_insert)
            frm.toggle_display("naming_series", true);
            frm.toggle_display("item_code", false);
        } else {
            // Saved doc: hide series picker, show item_code read-only
            frm.toggle_display("naming_series", false);
            frm.toggle_display("item_code", true);
            frm.set_df_property("item_code", "read_only", true);
            
            if (!frm.doc.is_promoted) {
                frm.add_custom_button(__("Promote to Item"), function() {
                    frappe.confirm(
                        __("This will create a new ERPNext Item from NPD Item <b>{0}</b> and open its full form for review before saving. Continue?", [frm.doc.name]),
                        function() {
                            frappe.show_progress(__("Preparing Item..."), 30, 100);
                            frappe.call({
                                method: "npd_management.npd_management.doctype.npd_item.npd_item.get_promotion_data",
                                args: { npd_item_name: frm.doc.name },
                                callback: function(r) {
                                    frappe.hide_progress();
                                    if (r.exc) return;
                                    let item_data = r.message;
                                    frappe.model.with_doctype("Item", function() {
                                        let doc = frappe.model.get_new_doc("Item");
                                        
                                        $.each(item_data, function(k, v) {
                                            if (Array.isArray(v)) {
                                                v.forEach(function(row_data) {
                                                    let child = frappe.model.add_child(doc, k);
                                                    $.extend(child, row_data);
                                                });
                                            } else if (k !== 'doctype' && k !== 'name') {
                                                doc[k] = v;
                                            }
                                        });
                                        
                                        frappe.set_route("Form", "Item", doc.name);
                                    });
                                }
                            });
                        }
                    );
                }).addClass("btn-primary");
            }

            // ── Sync Schema with Item (System / NPD Managers) ───────────────────
            if (frappe.user_roles.includes("System Manager") || frappe.user_roles.includes("NPD Manager") || frappe.user_roles.includes("Administrator")) {
                frm.add_custom_button(__("Sync Schema with Item"), function() {
                    frappe.confirm(
                        __("This will replicate the current ERPNext Item doctype schema (standard and custom fields) into NPD Item. Continue?"),
                        function() {
                            frappe.show_progress(__("Synchronizing schema..."), 50, 100);
                            frappe.call({
                                method: "npd_management.npd_management.doctype.npd_item.npd_item.sync_schema_from_item",
                                callback: function(r) {
                                    frappe.hide_progress();
                                    if (r.exc) return;
                                    frappe.msgprint({
                                        title: __("Sync Complete"),
                                        indicator: "green",
                                        message: r.message
                                    });
                                    frm.reload_doc();
                                }
                            });
                        }
                    );
                }, __("Actions"));
            }

            // ── Nutritional Profile button ─────────────────────────────────────
            frm.add_custom_button(__("Manage Nutritional Profile"), function() {
                // Check if there's an existing profile for this item
                frappe.db.get_list("Nutritional Profile", {
                    filters: { reference_doctype: "NPD Item", reference_name: frm.doc.name },
                    limit: 1,
                    fields: ["name"]
                }).then(function(existing) {
                    if (existing && existing.length > 0) {
                        // Open list filtered to this item
                        frappe.set_route("List", "Nutritional Profile", {
                            reference_doctype: "NPD Item",
                            reference_name: frm.doc.name
                        });
                    } else {
                        // Create a new profile pre-filled with this item
                        frappe.new_doc("Nutritional Profile", {
                            reference_doctype: "NPD Item",
                            reference_name: frm.doc.name,
                            is_default: 1
                        });
                    }
                });
            }, __("Nutritional"));
        }
    },
    setup: function(frm) {
        frm.set_query("npdi_default_nutritional_profile", function() {
            return {
                filters: {
                    docstatus: 1,
                    reference_doctype: "NPD Item",
                    reference_name: frm.doc.name
                }
            };
        });
    },
    npdi_include_in_nutrient_calc: function(frm) {
        if (frm.doc.npdi_include_in_nutrient_calc && !frm.doc.stock_uom) {
            frm.set_value("stock_uom", "Kg");
            frappe.show_alert({
                message: __("Defaulted Stock UOM to Kg for nutritional calculations."),
                indicator: "green"
            });
        }
    }
});

