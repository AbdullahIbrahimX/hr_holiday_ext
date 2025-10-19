from odoo import models,fields
from calendar import monthrange
from datetime import date

class AccrualPlanLevel(models.Model):
    _inherit = 'hr.leave.accrual.level'
    # frequency = fields.Selection(selection_add=[
    #     ('month_daily_divided', 'Monthly (Divided Daily)'),
    # ],ondelete={'month_daily_divided': 'set default'})

    def get_dynamic_daily_accrual(self, for_date=None):
        """Return adjusted daily accrual based on current month length."""
        self.ensure_one()
        if not for_date:
            for_date = date.today()

        if self.frequency != 'daily':
            return self.added_value

        _, days_in_month = monthrange(for_date.year, for_date.month)
        return self.added_value / days_in_month