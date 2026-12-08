import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from ob_poultry.poultry import accounting


class PoultryOutgrowerSettlement(Document):
	def validate(self):
		batch = frappe.get_doc("Poultry Batch", self.poultry_batch)
		if batch.flock_source != "Contract" or not batch.growing_charge_scheme:
			frappe.throw(
				_("Flock {0} is not a contract flock with a Growing Charge Scheme").format(batch.name)
			)
		self.farmer = batch.farmer
		self.growing_charge_scheme = batch.growing_charge_scheme
		self.fcr = batch.fcr
		self.mortality_pct = (
			flt(batch.total_mortality) / batch.initial_bird_count * 100 if batch.initial_bird_count else 0
		)

		self.total_live_weight_kg = flt(self.birds_delivered) * flt(self.avg_weight_kg)
		scheme = frappe.get_doc("Poultry Growing Charge Scheme", batch.growing_charge_scheme)
		self.rate_per_kg = scheme.get_rate_for_weight(flt(self.avg_weight_kg) * 1000)
		self.growing_charge = self.total_live_weight_kg * flt(self.rate_per_kg)
		self.performance_bonus = self.get_performance_bonus()
		self.input_deductions = self.get_input_deductions()
		# Money to two decimals so journal and payment amounts match to the cent.
		for field in ("growing_charge", "performance_bonus", "input_deductions"):
			self.set(field, flt(self.get(field), 2))
		self.net_payable = flt(self.growing_charge + self.performance_bonus - self.input_deductions, 2)
		self.validate_not_already_settled()

	def get_performance_bonus(self):
		settings = frappe.get_single("Poultry Settings")
		max_fcr = flt(settings.bonus_max_fcr)
		max_mortality = flt(settings.bonus_max_mortality_pct)
		rate = flt(settings.bonus_rate_per_kg)
		if not rate or not max_fcr or not self.fcr:
			return 0
		if flt(self.fcr) <= max_fcr and flt(self.mortality_pct) <= max_mortality:
			return self.total_live_weight_kg * rate
		return 0

	def get_input_deductions(self):
		return flt(
			frappe.db.sql(
				"""select sum(amount) from `tabPoultry Outgrower Input Issue`
				where poultry_batch = %s and docstatus = 1 and recoverable = 1""",
				self.poultry_batch,
			)[0][0]
		)

	def validate_not_already_settled(self):
		existing = frappe.db.exists(
			"Poultry Outgrower Settlement",
			{"poultry_batch": self.poultry_batch, "docstatus": 1, "name": ["!=", self.name or ""]},
		)
		if existing:
			frappe.throw(_("Flock {0} is already settled in {1}").format(self.poultry_batch, existing))

	def on_submit(self):
		frappe.db.set_value("Poultry Batch", self.poultry_batch, "growing_charge_amount", self.growing_charge)
		journal = accounting.make_settlement_journal(self)
		self.db_set(
			{"journal_entry": journal, "payment_status": "Unpaid" if journal else None, "paid_amount": 0}
		)

	def before_cancel(self):
		if flt(self.paid_amount):
			frappe.throw(_("Cancel the payments made against {0} first").format(self.journal_entry))

	def on_cancel(self):
		accounting.cancel_linked("Journal Entry", self.journal_entry)
		self.db_set("payment_status", None)
