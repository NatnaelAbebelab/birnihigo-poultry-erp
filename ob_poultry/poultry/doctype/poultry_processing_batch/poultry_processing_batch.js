frappe.ui.form.on("Poultry Processing Batch", {
	setup(frm) {
		frm.set_query("poultry_batch", () => ({ filters: { breed_type: "Broiler" } }));
		frm.set_query("site", () => ({ filters: { site_type: "Processing Plant" } }));
	},
	refresh(frm) {
		if (frm.doc.haccp_status) {
			frm.dashboard.set_headline_alert(
				frm.doc.haccp_status === "Pass"
					? `<span class="indicator green">${__("HACCP: Pass. Lot can be released.")}</span>`
					: `<span class="indicator red">${__("HACCP: Fail. Lot is on hold until inspections pass and chiller ≤ 4 °C.")}</span>`,
			);
		}
		if (!frm.is_new()) {
			frm.add_custom_button(__("Trace Back"), () => {
				frappe.set_route("query-report", "Poultry Traceability", { processing_batch: frm.doc.name });
			});
		}
		if (frm.doc.stock_entry) {
			frm.add_custom_button(
				__("Stock Entry"),
				() => frappe.set_route("Form", "Stock Entry", frm.doc.stock_entry),
				__("View"),
			);
		}
		if (frm.doc.docstatus === 0 && frm.doc.dressed_weight_kg && !(frm.doc.outputs || []).length) {
			frm.add_custom_button(__("Standard Output Split"), () => fill_standard_outputs(frm));
		}
		const byproducts = (frm.doc.offal_kg || 0) + (frm.doc.feathers_kg || 0) + (frm.doc.blood_kg || 0);
		if (frm.doc.docstatus === 1 && byproducts > 0) {
			frm.add_custom_button(
				__("Send By-products to Rendering"),
				() => {
					frappe.new_doc("Poultry Rendering Batch", {
						processing_batch: frm.doc.name,
						rendering_date: frm.doc.processing_date,
						offal_kg: frm.doc.offal_kg,
						feathers_kg: frm.doc.feathers_kg,
						blood_kg: frm.doc.blood_kg,
					});
				},
				__("Create"),
			);
		}
	},
});

// Typical broiler yields: products as a share of dressed weight, by-products as a share of live weight.
const STANDARD_SPLIT = [
	["Whole Bird - Fresh", 0.42, "dressed", "Chiller"],
	["Whole Bird - Frozen", 0.33, "dressed", "Frozen Store"],
	["Breast Fillet", 0.12, "dressed", "Frozen Store"],
	["Leg Quarter", 0.1, "dressed", "Frozen Store"],
	["Giblets", 0.03, "dressed", "Chiller"],
	["Offal (to Rendering)", 0.085, "live", null],
	["Feathers (to Rendering)", 0.065, "live", null],
	["Blood (to Rendering)", 0.035, "live", null],
];

async function fill_standard_outputs(frm) {
	const rooms = await frappe.db.get_list("Poultry Cold Room", {
		filters: { is_active: 1 },
		fields: ["name", "room_type"],
	});
	const room_for = (type) => (rooms.find((r) => r.room_type === type) || {}).name;
	frm.clear_table("outputs");
	STANDARD_SPLIT.forEach(([product, share, base, room_type]) => {
		const kg = flt((base === "dressed" ? frm.doc.dressed_weight_kg : frm.doc.live_weight_kg) * share, 1);
		const row = frm.add_child("outputs", { product, quantity_kg: kg });
		if (room_type) {
			row.storage = room_for(room_type);
			row.brand = "Baraka Premium Chicken";
			row.pack_count = product.startsWith("Whole") ? Math.floor(kg / 1.6) : Math.floor(kg);
		}
	});
	frm.refresh_field("outputs");
	frm.dirty();
	frappe.show_alert({
		message: __("Standard split filled. Adjust the kilograms to the scale readings, then save."),
		indicator: "green",
	});
}

frappe.ui.form.on("Poultry Processing Batch", {
	poultry_batch(frm) {
		if (!frm.doc.poultry_batch || frm.doc.birds_received) return;
		frappe.db
			.get_value("Poultry Batch", frm.doc.poultry_batch, "current_bird_count")
			.then(({ message }) => {
				if (message?.current_bird_count) frm.set_value("birds_received", message.current_bird_count);
			});
	},
});

frappe.ui.form.on("Poultry Processing Output", {
	outputs_add(frm, cdt, cdn) {
		frappe.model.set_value(cdt, cdn, "brand", "Baraka Premium Chicken");
	},
});
