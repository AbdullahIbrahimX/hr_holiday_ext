from odoo import api, fields, models
import uuid

from odoo.exceptions import UserError


class ResourceCalendarLeaves(models.Model):
    _inherit = "resource.calendar.leaves"

    # This is for public holidays to sync with other companies

    # NEW: pick which companies; we’ll apply to their branches (child_of)
    target_company_ids = fields.Many2many(
        "res.company",
        string="Apply to branches of",
        help="Pick one or more companies. This public time off will be "
             "replicated to the working schedules of all branches of the "
             "selected companies (child companies)."
    )
    # Internal key to keep master & clones in sync
    propagation_key = fields.Char(index=True, copy=False)

    is_clone = fields.Boolean(
        string="Is Clone",
        compute="_compute_is_clone",
        store=True,
        index=True,
        readonly=True,
        help="Technical flag set on entries propagated to other calendars."
    )

    # ---------------------------- helpers ----------------------------

    def _has_child_branches(self, company):
        """Return True if company has at least one descendant (excluding itself)."""
        return bool(self.env['res.company'].search_count([
            ('id', 'child_of', company.id),
            ('id', '!=', company.id),
        ]))

    def _move_master_to_company_calendar(self, selected_company):
        """Move this master line to a calendar that belongs to selected_company."""
        self.ensure_one()
        # Already on the right company?
        if self.calendar_id.company_id == selected_company:
            return

        Calendar = self.env['resource.calendar']

        # Prefer a calendar with the same name under the target company
        target_cal = Calendar.search([
            ('company_id', '=', selected_company.id),
            ('name', '=', self.calendar_id.name),
        ], limit=1)

        # Fallback: any calendar of that company
        if not target_cal:
            target_cal = Calendar.search([('company_id', '=', selected_company.id)], limit=1)

        if not target_cal:
            raise UserError(
                "No Working Hours found for company " + selected_company.display_name
                + "\nCreate a Working Hours record for that company first."
            )

        # Move master to that calendar (no propagation side-effects during the move)
        self.with_context(no_propagate_public_holiday=True).write(
            {'calendar_id': target_cal.id, 'company_id': selected_company.id}
        )

    def _first_root_company(self):
        """Deterministic 'first' root company (Many2many has no order → use smallest ID)."""
        self.ensure_one()
        return self.target_company_ids and self.target_company_ids.sorted("id")[0] or False

    def _branches_only(self):
        """All descendants of target_company_ids EXCLUDING the roots themselves."""
        self.ensure_one()
        if not self.target_company_ids:
            return self.env['res.company']
        descendants = self.env['res.company'].search([
            ('id', 'child_of', self.target_company_ids.ids)
        ])
        return descendants - self.target_company_ids

    # ----------------------------- create -----------------------------

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if self.env.context.get("no_propagate_public_holiday"):
            return records

        for rec in records:
            if not rec.target_company_ids:
                # No propagation requested
                continue

            # 1) Ensure master sits on the FIRST selected company (root), before cloning.
            first_company = rec._first_root_company()
            if first_company:
                rec._move_master_to_company_calendar(first_company)

            # 2) No branches under a single selected root? → nothing to propagate.
            branches = rec._branches_only()
            if not branches:
                continue

            # 3) Assign a stable key on first create (used by all clones)
            if not rec.propagation_key:
                rec.propagation_key = uuid.uuid4().hex

            # 4) Create clones ONLY on calendars belonging to BRANCHES (exclude roots)
            calendars = self.env["resource.calendar"].search([
                ("company_id", "in", branches.ids)
            ])

            for cal in calendars:
                # Note: we don't subtract rec.calendar_id here because the master
                #       lives on a ROOT company calendar; 'branches' excludes roots,
                #       so we never hit the master’s calendar anyway.
                self.with_context(no_propagate_public_holiday=True).create({
                    "name": rec.name,
                    "date_from": rec.date_from,
                    "date_to": rec.date_to,
                    "calendar_id": cal.id,
                    "resource_id": False,
                    "time_type": rec.time_type,
                    "propagation_key": rec.propagation_key,
                    # IMPORTANT: clones do not re-propagate
                    "target_company_ids": [(5, 0, 0)],
                })
        return records

    # ----------------------------- sync/find -----------------------------

    def _sync_clones_domain(self):
        """Locate all clones that belong to this master’s propagation set."""
        self.ensure_one()
        if not self.propagation_key:
            return [("id", "=", 0)]
        return [("propagation_key", "=", self.propagation_key), ("id", "!=", self.id)]

    # ------------------------------ write ------------------------------

    def write(self, vals):
        """Unified write:
           - runs normal write,
           - syncs simple fields to clones,
           - re-applies propagation when target companies change,
             always keeping master on the first root and cloning to branches-only.
        """
        # --- Pre-snapshot for selection change detection ---
        selection_changed = 'target_company_ids' in vals
        selection_was = {}
        if selection_changed:
            for r in self:
                selection_was[r.id] = set(r.target_company_ids.ids)

        res = super().write(vals)

        if self.env.context.get('no_propagate_public_holiday'):
            return res

        # --- Sync user-meaningful fields to clones (not selection/company/calendar) ---
        sync_fields = {"name", "date_from", "date_to", "time_type"}
        to_sync = {k: v for k, v in vals.items() if k in sync_fields}
        if to_sync:
            for rec in self:
                if not rec.propagation_key or getattr(rec, 'is_clone', False):
                    continue
                clones = self.search([
                    ("propagation_key", "=", rec.propagation_key),
                    ("id", "!=", rec.id),
                ])
                if clones:
                    clones.with_context(no_propagate_public_holiday=True).write(to_sync)

        # --- Re-apply when target companies selection changes (master only) ---
        if selection_changed:

            for rec in self:

                if getattr(rec, 'is_clone', False):
                    continue
                rec.invalidate_recordset(['target_company_ids'])
                before = selection_was.get(rec.id, set())
                after = set(rec.target_company_ids.ids)

                # Cleared: remove ALL existing clones, do NOT recreate
                if before and not after:
                    self.search(rec._sync_clones_domain()).with_context(
                        no_propagate_public_holiday=True
                    ).unlink()
                    continue

                # Changed / newly set: move master to first root, then clone to branches-only
                if before != after and after:
                    # ensure master on first root
                    first_company = rec._first_root_company()
                    if first_company:
                        rec._move_master_to_company_calendar(first_company)

                    # rebuild clones
                    self.search(rec._sync_clones_domain()).with_context(
                        no_propagate_public_holiday=True
                    ).unlink()

                    branches = rec._branches_only()
                    if branches:
                        if not rec.propagation_key:
                            rec.propagation_key = uuid.uuid4().hex
                        calendars = self.env["resource.calendar"].search([
                            ("company_id", "in", branches.ids)
                        ])
                        if calendars:
                            payloads = [{
                                "name": rec.name,
                                "date_from": rec.date_from,
                                "date_to": rec.date_to,
                                "calendar_id": cal.id,
                                "resource_id": False,
                                "time_type": rec.time_type,
                                "propagation_key": rec.propagation_key,
                                "target_company_ids": [(5, 0, 0)],
                            } for cal in calendars]
                            self.with_context(no_propagate_public_holiday=True).create(payloads)

        return res

    # ----------------------------- unlink ------------------------------

    def unlink(self):
        for rec in self:
            if rec.propagation_key and not self.env.context.get("no_propagate_public_holiday"):
                clones = self.search(rec._sync_clones_domain())
                if clones:
                    clones.with_context(no_propagate_public_holiday=True).unlink()
        return super().unlink()

    # --------------------------- manual reapply -------------------------

    def action_reapply_to_selected_branches(self):
        for rec in self:
            # keep master on the first root
            first_company = rec._first_root_company()
            if first_company:
                rec._move_master_to_company_calendar(first_company)

            # remove existing clones
            self.search(rec._sync_clones_domain()).with_context(
                no_propagate_public_holiday=True
            ).unlink()

            # only (re)build on branches
            branches = rec._branches_only()
            if not branches:
                continue

            if not rec.propagation_key:
                rec.propagation_key = uuid.uuid4().hex

            calendars = self.env["resource.calendar"].search([
                ("company_id", "in", branches.ids)
            ])
            if calendars:
                self.with_context(no_propagate_public_holiday=True).create([{
                    "name": rec.name,
                    "date_from": rec.date_from,
                    "date_to": rec.date_to,
                    "calendar_id": c.id,
                    "resource_id": False,
                    "time_type": rec.time_type,
                    "propagation_key": rec.propagation_key,
                    "target_company_ids": [(5, 0, 0)],
                } for c in calendars])

    # ------------------------ compute: is_clone -------------------------

    @api.depends("propagation_key", "target_company_ids")
    def _compute_is_clone(self):
        for rec in self:
            # Clones: share a propagation_key but carry NO target_company_ids
            rec.is_clone = bool(rec.propagation_key and not rec.target_company_ids)
