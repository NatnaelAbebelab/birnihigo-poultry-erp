frappe.query_reports["Poultry Traceability"] = {
	filters: [
		{
			fieldname: "processing_batch",
			label: __("Processing Lot"),
			fieldtype: "Link",
			options: "Poultry Processing Batch",
		},
		{
			fieldname: "poultry_batch",
			label: __("Or Broiler Flock"),
			fieldtype: "Link",
			options: "Poultry Batch",
		},
	],
	formatter(value, row, column, data, default_formatter) {
		value = default_formatter(value, row, column, data);
		if (column.fieldname === "stage" && data && data.level === 0) value = `<b>${value}</b>`;
		if (column.fieldname === "status" && data) {
			const color = {
				Pass: "green",
				OK: "green",
				Released: "green",
				Breach: "red",
				Fail: "red",
				"HACCP Hold": "red",
			}[data.status];
			if (color) value = `<span class="indicator-pill ${color}">${data.status}</span>`;
		}
		return value;
	},
	tree: true,
	name_field: "stage",
	parent_field: "parent_stage",
	initial_depth: 3,
};
