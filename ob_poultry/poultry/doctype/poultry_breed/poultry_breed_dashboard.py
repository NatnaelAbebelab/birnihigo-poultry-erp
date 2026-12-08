from frappe import _


def get_data():
	return {
		"fieldname": "breed",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Flocks"), "items": ["Poultry Batch"]},
			{
				"label": _("Standards"),
				"items": ["Poultry Benchmark", "Poultry Vaccination Schedule Template"],
			},
		],
	}
