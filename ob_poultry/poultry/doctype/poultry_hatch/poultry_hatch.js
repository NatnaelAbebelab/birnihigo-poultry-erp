frappe.ui.form.on("Poultry Hatch", {
	setup(frm) {
		frm.set_query("parent_flock", () => ({ filters: { breed_type: "Breeder" } }));
	},
});
