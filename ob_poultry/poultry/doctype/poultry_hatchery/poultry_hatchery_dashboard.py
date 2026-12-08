from frappe import _


def get_data():
	return {
		"fieldname": "hatchery",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Hatches"), "items": ["Poultry Hatch"]},
		],
	}
