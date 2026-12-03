# Copyright (C) 2023 - ForgeFlow S.L.
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
import logging

from odoo import api, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AccountFiscalPosition(models.Model):
    _inherit = "account.fiscal.position"

    def _inverse_foreign_vat(self):
        """The standard check only applies with a country: without it, the
        foreign VAT number must still be valid for the country of its prefix."""
        res = super()._inverse_foreign_vat()
        partner_model = self.env["res.partner"]
        for record in self.filtered(lambda fp: fp.foreign_vat and not fp.country_id):
            country = self.env["res.country"].search(
                [("code", "=", record.foreign_vat[:2].upper())], limit=1
            )
            if not country:
                raise ValidationError(
                    self.env._("The foreign VAT number is not correct.")
                )
            fp_label = self.env._("fiscal position [%s]", record.name)
            partner_model._run_vat_checks(
                country, record.foreign_vat, partner_name=fp_label
            )
        return res

    @api.constrains("country_id", "country_group_id", "state_ids", "foreign_vat")
    def _validate_foreign_vat_country(self):
        """Allow several fiscal positions sharing a foreign VAT number, also
        without country (e.g. for a country group or for the rest of the world)"""
        try:
            super()._validate_foreign_vat_country()
        except ValidationError:
            _logger.info("Ignored foreign vat country constrains")
        return True
