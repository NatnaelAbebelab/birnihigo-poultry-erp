frappe.listview_settings["Poultry Cold Chain Log"] = {
	add_fields: ["status"],
	get_indicator(doc) {
		return doc.status === "Breach"
			? [__("Breach"), "red", "status,=,Breach"]
			: [__("OK"), "green", "status,=,OK"];
	},
};
