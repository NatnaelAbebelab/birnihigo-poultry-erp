from frappe import _


def get_data():
	return {
		"fieldname": "cold_room",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Monitoring"), "items": ["Poultry Cold Chain Log"]},
		],
	}
