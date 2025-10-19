from odoo import models, fields
from odoo.exceptions import UserError


class HolidaysAllocation(models.Model):
    _inherit = 'hr.leave.allocation'
    precise_accrual_counter = fields.Float(
        string="Precise Accrual",
        digits=(16, 18),
        help="Internal high-precision accrual tracking to avoid rounding issues."
    )

    barcode = fields.Char(
        string="Badge ID",
        related="employee_id.barcode",  # Path to the field in the related model
        store=True  # Optional: makes it searchable, filterable, and sortable
    )

    x_import_allocation_type = fields.Selection(
        [("regular", "Regular"), ("accrual", "Accrual")],
        string="Allocation Type (Import)", default="regular"
    )

    def _add_days_to_allocation(self, current_level, current_level_maximum_leave, leaves_taken, period_start,
                                period_end):
        self.ensure_one()

        # Use our dynamic method if frequency is daily
        if current_level.frequency == 'daily':
            # last call will get 1 day after the start date in the allocation so specify the allocation from one day earlier
            added_days = current_level.get_dynamic_daily_accrual(for_date=self.lastcall)
        else:
            added_days = self._process_accrual_plan_level(
                current_level, period_start, self.lastcall, period_end, self.nextcall)

        self.precise_accrual_counter += added_days
        # print(str(self.precise_accrual_counter) + "-" + str(added_days) + "-" +str(self.nextcall) + "-" +str(self.lastcall) + "-" + str(period_start))
        self.number_of_days = round(self.precise_accrual_counter, 2)

        # Cap enforcement if needed
        if current_level.cap_accrued_time:
            self.number_of_days = min(self.number_of_days, current_level_maximum_leave + leaves_taken)

    def create(self, vals_list):
        for vals in vals_list:
            if isinstance(vals, str):
              continue
            elif vals.get("x_import_allocation_type"):
                alloc_type = vals.pop("x_import_allocation_type", False)

                if alloc_type:
                    if alloc_type not in ("regular", "accrual"):
                        raise UserError("Invalid Allocation Type")
                    vals["allocation_type"] = alloc_type

        return super().create(vals_list)
