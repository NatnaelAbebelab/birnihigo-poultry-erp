from frappe import _


def get_data():
	return {
		"fieldname": "site",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Facilities"), "items": ["Poultry Shed", "Poultry Hatchery", "Poultry Cold Room"]},
			{"label": _("Flocks & Outgrowers"), "items": ["Poultry Batch", "Poultry Farmer"]},
			{
				"label": _("Processing & Waste"),
				"items": [
					"Poultry Processing Batch",
					"Poultry Rendering Batch",
					"Poultry Waste Recovery Log",
				],
			},
		],
	}
