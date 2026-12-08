import frappe
from frappe import _
from frappe.model.document import Document


class PoultryShed(Document):
	def validate(self):
		if self.capacity is not None and self.capacity <= 0:
			frappe.throw(_("Capacity must be greater than zero"))
		self.set_occupancy()

	def set_occupancy(self):
		active = (
			frappe.db.sql(
				"select count(*), coalesce(sum(current_bird_count), 0) from `tabPoultry Batch` where shed=%s and status='Active'",
				self.name,
			)[0]
			if not self.is_new()
			else (0, 0)
		)
		self.active_flocks = int(active[0])
		self.birds_in_shed = int(active[1])
		self.available_capacity = max((self.capacity or 0) - self.birds_in_shed, 0)
		self.occupancy_status = "Occupied" if self.active_flocks else "Empty"
		if self.active_flocks and not self.is_active:
			frappe.throw(
				_("Shed {0} still has {1} active flock(s); close them before deactivating it").format(
					self.name, self.active_flocks
				)
			)


def update_occupancy(shed):
	"""Recompute a shed's occupancy after a flock is placed, logged, closed or deleted."""
	if not shed or not frappe.db.exists("Poultry Shed", shed):
		return
	count, birds = frappe.db.sql(
		"select count(*), coalesce(sum(current_bird_count), 0) from `tabPoultry Batch` where shed=%s and status='Active'",
		shed,
	)[0]
	capacity = frappe.db.get_value("Poultry Shed", shed, "capacity") or 0
	frappe.db.set_value(
		"Poultry Shed",
		shed,
		{
			"active_flocks": int(count),
			"birds_in_shed": int(birds),
			"available_capacity": max(capacity - int(birds), 0),
			"occupancy_status": "Occupied" if count else "Empty",
		},
		update_modified=False,
	)


def active_birds_in_shed(shed, exclude_batch=None):
	return int(
		frappe.db.sql(
			"select coalesce(sum(current_bird_count), 0) from `tabPoultry Batch` where shed=%s and status='Active' and name!=%s",
			(shed, exclude_batch or ""),
		)[0][0]
	)
