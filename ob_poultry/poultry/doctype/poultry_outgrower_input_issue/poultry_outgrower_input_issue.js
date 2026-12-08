frappe.ui.form.on("Poultry Outgrower Input Issue", {
	setup(frm) {
		frm.set_query("poultry_batch", () => ({
			filters: frm.doc.farmer
				? { farmer: frm.doc.farmer, status: "Active" }
				: { flock_source: "Contract", status: "Active" },
		}));
		frm.set_query("source_warehouse", () => ({ filters: { is_group: 0 } }));
	},
	refresh(frm) {
		// A new issue already defaults to the first input type, which doesn't fire its change event.
		if (frm.is_new() && frm.doc.input_type && !frm.doc.item && !frm.doc.source_warehouse)
			frm.trigger("input_type");
		if (frm.doc.stock_entry) {
			frm.add_custom_button(
				__("Stock Entry"),
				() => frappe.set_route("Form", "Stock Entry", frm.doc.stock_entry),
				__("View"),
			);
		}
	},
	input_type(frm) {
		const type = frm.doc.input_type;
		const uom =
			{
				"Day-old Chicks": "Birds",
				Feed: "Bag (25 kg)",
				"Vaccine & Medicine": "Dose",
				Equipment: "Unit",
			}[type] || "Visit";
		frm.set_value("uom", uom);
		if (uom === "Visit") {
			frm.set_value({ item: null, source_warehouse: null, recoverable: 0 });
			return;
		}
		frappe
			.xcall("ob_poultry.poultry.accounting.get_input_defaults", { input_type: type, uom })
			.then((d) => {
				if (d.item) frm.set_value("item", d.item);
				if (d.source_warehouse) frm.set_value("source_warehouse", d.source_warehouse);
				if (d.rate && !frm.doc.rate) frm.set_value("rate", d.rate);
			});
	},
	item(frm) {
		if (!frm.doc.item || frm.doc.rate) return;
		frappe.db.get_value("Item", frm.doc.item, "valuation_rate").then(({ message }) => {
			const rate = (message?.valuation_rate || 0) * (frm.doc.uom === "Bag (25 kg)" ? 25 : 1);
			if (rate) frm.set_value("rate", rate);
		});
	},
	quantity: (frm) => frm.set_value("amount", (frm.doc.quantity || 0) * (frm.doc.rate || 0)),
	rate: (frm) => frm.set_value("amount", (frm.doc.quantity || 0) * (frm.doc.rate || 0)),
});
