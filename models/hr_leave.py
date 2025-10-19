from odoo import models, fields, api
from calendar import monthrange
from datetime import date
import math
from odoo.exceptions import ValidationError


class HRLeaveReportExt(models.Model):
    _inherit = "hr.leave.report.calendar"

    barcode = fields.Char(
        string="Badge ID",
        related="employee_id.barcode",  # Path to the field in the related model
        store=True,  # Optional: makes it searchable, filterable, and sortable
    )


class HRLeaveExt(models.Model):
    _inherit = "hr.leave"

    barcode = fields.Char(
        string="Badge ID",
        related="employee_id.barcode",  # Path to the field in the related model
        store=True,  # Optional: makes it searchable, filterable, and sortable
    )

    overlap_note = fields.Text(compute="_compute_overlap_note", store=False)

    paid_leave = fields.Boolean(
        string="Paid Leave",
        default=False,
        help="If checked, this leave is considered a paid leave.",
    )

    is_annual_leave = fields.Boolean(related="holiday_status_id.is_annual_leave")

    include_public_holidays = fields.Boolean(
        string="Include Public Holidays",
        default=False,
        help="If checked, public holidays will be included in the leave duration calculation.",
    )

    @api.depends(
        "date_from",
        "date_to",
        "resource_calendar_id",
        "holiday_status_id.request_unit",
        "include_public_holidays",
    )
    def _compute_duration(self):
        super()._compute_duration()

    def _get_duration(self, check_leave_type=True, resource_calendar=None):
        days, hours = super()._get_duration(
            check_leave_type=check_leave_type, resource_calendar=resource_calendar
        )

        # Holiday Middle -start before and end after
        # before
        # end
        #
        # Start Before and end in the holiday
        # start in and ends after
        # start in and ends in

        if self.include_public_holidays:
            public_holidays = self.env["resource.calendar.leaves"].search(
                [
                    ("date_from", "<=", self.date_to),
                    ("date_to", ">=", self.date_from),
                    (
                        "resource_id",
                        "=",
                        False,
                    ),
                ]
            )
            hours_per_day = hours / days
            for holiday in public_holidays:
                # Calculate the duration of the public holiday within the leave period

                holiday_start = max(self.date_from, holiday.date_from)

                holiday_end = min(self.date_to, holiday.date_to)

                delta = holiday_end - holiday_start
                delta_days = math.ceil(delta.seconds / 60 / 60 / 24)
                days += delta_days
                hours += delta_days * hours_per_day

        return (days, hours)

    def format_employee_list(self, names):
        """Format a list of names nicely: 'A', 'A and B', 'A, B and C'."""
        if not names:
            return ""
        if len(names) == 1:
            return names[0]
        if len(names) == 2:
            return "%s and %s" % (names[0], names[1])
        return "%s and %s" % (", ".join(names[:-1]), names[-1])

    @api.depends("date_from", "date_to", "employee_id")
    def _compute_overlap_note(self):
        for leave in self:
            note = False
            emp = leave.employee_id
            if (
                not emp
                or not emp.department_id
                or not leave.date_from
                or not leave.date_to
            ):
                leave.overlap_note = False
                continue

            domain = [
                ("employee_id", "!=", emp.id),
                ("state", "in", ["confirm", "validate1", "validate"]),
                ("company_id", "=", emp.company_id.id),
                ("employee_id.department_id", "=", emp.department_id.id),
                # overlap: A.start <= B.end and A.end >= B.start
                ("date_from", "<=", leave.date_to),
                ("date_to", ">=", leave.date_from),
            ]

            overlaps = self.env["hr.leave"].search(domain)
            # Unique employees (exclude self if any)
            emp_names = sorted(
                {l.employee_id.name for l in overlaps if l.employee_id != emp}
            )

            if emp_names:
                listed = self.format_employee_list(emp_names)
                note = (
                    "⚠ Other employees from your department are on leave during this period: "
                    + listed
                )

            leave.overlap_note = note

    def get_leave_days_sum_this_year(self, employee, leave_type):
        """Return the total number of days of a leave type for an employee in current year."""
        today = fields.Date.context_today(self)
        year_start = date(today.year, 1, 1)
        year_end = date(today.year, 12, 31)

        domain = [
            ("employee_id", "=", employee.id),
            ("holiday_status_id", "=", leave_type.id),
            ("state", "in", ["validate", "validate1"]),  # only approved
            ("request_date_from", "<=", year_end),
            ("request_date_to", ">=", year_start),
        ]
        leaves = self.env["hr.leave"].search(domain)
        return sum(leaves.mapped("number_of_days"))

    def get_number_of_used_leaves_type(self, employee, leave_type):
        domain = [
            ("employee_id", "=", employee.id),
            ("holiday_status_id", "=", leave_type.id),
            ("state", "in", ["validate", "validate1"]),  # only approved
        ]
        return self.env["hr.leave"].search_count(domain)

    def action_approve(self):
        # max_days_at_once
        if self.number_of_days > self.holiday_status_id.max_days_at_once != 0:
            raise ValidationError(
                "The requested number of days exceeds the maximum allowed for this time off which is "
                + str(self.holiday_status_id.max_days_at_once)
                + " days"
            )
        # claimed_after_days
        start_date = self.employee_id.contract_id.date_start
        diff_days = (date.today() - start_date).days
        years = self.holiday_status_id.claimed_after_days / 365
        remaining_days = abs(self.holiday_status_id.claimed_after_days - diff_days)
        print(diff_days)
        if diff_days < self.holiday_status_id.claimed_after_days != 0:
            raise ValidationError(
                "The requested time off cannot be granted until you reach "
                + str(years)
                + " years of continuous service.\nYou are currently "
                + str(remaining_days)
                + " days away from meeting the requirement"
            )
        # max_days_at_year
        used_days = self.get_leave_days_sum_this_year(
            self.employee_id, self.holiday_status_id
        )
        about_to_use_days = self.number_of_days + used_days
        left_days = self.holiday_status_id.max_days_at_year - used_days
        if about_to_use_days > self.holiday_status_id.max_days_at_year != 0:
            raise ValidationError(
                "The yearly allowance for this type of leave is "
                + str(self.holiday_status_id.max_days_at_year)
                + " days.\n"
                + "You still have "
                + str(left_days)
                + " day/s left"
            )

        # allowed_times
        number_of_times_used = self.get_number_of_used_leaves_type(
            self.employee_id, self.holiday_status_id
        )
        if number_of_times_used >= self.holiday_status_id.allowed_times != 0:
            raise ValidationError(
                "The time off is allowed "
                + str(self.holiday_status_id.allowed_times)
                + " times.\n"
                + "You used it "
                + str(number_of_times_used)
                + " time/s"
            )

        result = super(HRLeaveExt, self).action_approve()
        return result
