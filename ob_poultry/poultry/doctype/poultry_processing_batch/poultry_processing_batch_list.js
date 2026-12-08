frappe.listview_settings["Poultry Processing Batch"] = {
	add_fields: ["haccp_status", "docstatus"],
	get_indicator(doc) {
		if (doc.docstatus === 1) return [__("Released"), "green", "docstatus,=,1"];
		if (doc.docstatus === 2) return [__("Cancelled"), "gray", "docstatus,=,2"];
		if (doc.haccp_status === "Fail") return [__("HACCP Hold"), "red", "haccp_status,=,Fail"];
		return [__("Draft"), "orange", "docstatus,=,0"];
	},
};
