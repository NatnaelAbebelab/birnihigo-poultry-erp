frappe.query_reports["BIOS Outgrower Summary"] = {
	filters: [
		{ fieldname: "program", label: __("Program"), fieldtype: "Select", options: "\nBIOS\nCBF" },
		{ fieldname: "cohort", label: __("Cohort"), fieldtype: "Data" },
		{ fieldname: "gender", label: __("Gender"), fieldtype: "Select", options: "\nFemale\nMale" },
		{ fieldname: "site", label: __("Cluster"), fieldtype: "Link", options: "Poultry Site" },
	],
};
