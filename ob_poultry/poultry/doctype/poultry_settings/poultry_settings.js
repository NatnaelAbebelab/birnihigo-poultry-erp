frappe.ui.form.on("Poultry Settings", {
	refresh(frm) {
		frm.add_custom_button(
			__("Create Default Masters"),
			() => {
				frm.call({ doc: frm.doc, method: "create_default_masters", freeze: true }).then((r) => {
					const created = r.message || [];
					frappe.msgprint({
						title: __("Default masters"),
						indicator: "green",
						message: created.length
							? __("Created:") + "<ul><li>" + created.join("</li><li>") + "</li></ul>"
							: __("Everything was already in place."),
					});
					frm.reload_doc();
				});
			},
			__("Setup"),
		);

		frm.add_custom_button(
			__("Apply Approval Workflows"),
			() => {
				frm.call({ doc: frm.doc, method: "apply_approval_workflows", freeze: true }).then((r) => {
					frappe.msgprint({
						title: __("Approval workflows applied"),
						indicator: "green",
						message: "<ul><li>" + (r.message || []).join("</li><li>") + "</li></ul>",
					});
					frm.reload_doc();
				});
			},
			__("Setup"),
		);

		frm.add_custom_button(
			__("Reset Approval Matrix to Defaults"),
			() => {
				frappe.confirm(__("Replace the approval matrix with the default steps?"), () =>
					frm
						.call({ doc: frm.doc, method: "load_default_approval_matrix", freeze: true })
						.then(() => frm.reload_doc()),
				);
			},
			__("Setup"),
		);

		frm.set_query("default_feed_warehouse", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
		frm.set_query("bios_warehouse", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("chick_warehouse", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
		frm.set_query("growing_charge_account", () => ({
			filters: { company: frm.doc.company, is_group: 0, root_type: "Expense" },
		}));
		frm.set_query("input_recovery_account", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
	},
});
