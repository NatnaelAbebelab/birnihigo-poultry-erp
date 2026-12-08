from frappe import _


def get_data():
	return {
		"fieldname": "processing_batch",
		"non_standard_fieldnames": {},
		"transactions": [
			{"label": _("Downstream"), "items": ["Poultry Rendering Batch", "Poultry Cold Chain Log"]},
		],
	}
