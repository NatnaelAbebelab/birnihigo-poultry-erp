frappe.query_reports["Poultry Processing Yield"] = {
	filters: [
		{
			fieldname: "from_date",
			label: __("From Date"),
			fieldtype: "Date",
			default: frappe.datetime.add_months(frappe.datetime.get_today(), -2),
		},
		{
			fieldname: "to_date",
			label: __("To Date"),
			fieldtype: "Date",
			default: frappe.datetime.get_today(),
		},
		{
			fieldname: "flock_source",
			label: __("Flock Source"),
			fieldtype: "Select",
			options: "\nOwned\nContract",
		},
	],
};
