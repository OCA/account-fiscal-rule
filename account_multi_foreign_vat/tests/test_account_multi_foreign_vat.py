# Copyright 2023 ForgeFlow S.L. (https://www.forgeflow.com)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).
from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged("post_install", "-at_install")
class TestAccountMultiForeignVat(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fp_model = cls.env["account.fiscal.position"]
        cls.country_dk = cls.env.ref("base.dk")
        cls.country_it = cls.env.ref("base.it")
        cls.valid_vat_dk = "DK12345674"
        cls.foreign_vat_it = "IT00179829999"
        tax_group_it = cls.env["account.tax.group"].create(
            {"name": "IT VAT", "country_id": cls.country_it.id}
        )
        cls.tax_it = cls.env["account.tax"].create(
            {
                "name": "IT VAT 22%",
                "tax_group_id": tax_group_it.id,
                "amount": 22.0,
                "type_tax_use": "sale",
                "country_id": cls.country_it.id,
            }
        )

    def test_multiple_fiscal_positions_same_vat(self):
        fiscal_position_1 = self.fp_model.create(
            {
                "name": "Denmark Fiscal Position 1",
                "country_id": self.country_dk.id,
                "foreign_vat": self.valid_vat_dk,
            }
        )
        fiscal_position_2 = self.fp_model.create(
            {
                "name": "Denmark Fiscal Position 2",
                "country_id": self.country_dk.id,
                "foreign_vat": self.valid_vat_dk,
            }
        )
        self.assertEqual(fiscal_position_2.foreign_vat, fiscal_position_1.foreign_vat)
        self.assertEqual(fiscal_position_2.country_id, fiscal_position_1.country_id)
        # An invalid VAT number is still refused
        with self.assertRaises(ValidationError):
            self.fp_model.create(
                {
                    "name": "Denmark Fiscal Position 3",
                    "country_id": self.country_dk.id,
                    "foreign_vat": "INVALID VAT",
                }
            )

    def test_foreign_vat_without_country(self):
        """A foreign VAT number can be used for a country group or for the rest
        of the world, without country"""
        fp_eu = self.fp_model.create(
            {
                "name": "EU Countries",
                "auto_apply": True,
                "country_group_id": self.env.ref("base.europe").id,
                "foreign_vat": self.foreign_vat_it,
            }
        )
        fp_world = self.fp_model.create(
            {"name": "3rd Countries", "foreign_vat": self.foreign_vat_it}
        )
        self.assertFalse(fp_eu.country_id)
        self.assertFalse(fp_world.country_id)
        # Without country, the number must be valid for the country of its prefix
        with self.assertRaises(ValidationError):
            self.fp_model.create({"name": "Wrong", "foreign_vat": "IT123"})
        with self.assertRaises(ValidationError):
            self.fp_model.create({"name": "Wrong", "foreign_vat": "XX123"})

    def _create_invoice_with_tax(self, fiscal_position):
        return self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": self.partner_a.id,
                "fiscal_position_id": fiscal_position.id,
                "invoice_date": "2026-01-01",
                "invoice_line_ids": [
                    Command.create(
                        {
                            "name": "Line",
                            "quantity": 1,
                            "price_unit": 100.0,
                            "tax_ids": [Command.set(self.tax_it.ids)],
                        }
                    )
                ],
            }
        )

    def test_invoice_with_foreign_taxes(self):
        """Taxes of the foreign VAT country can be used with fiscal positions
        defined for a country group including it or without country"""
        fp_eu = self.fp_model.create(
            {
                "name": "EU Countries",
                "country_group_id": self.env.ref("base.europe").id,
                "foreign_vat": self.foreign_vat_it,
            }
        )
        fp_world = self.fp_model.create(
            {"name": "3rd Countries", "foreign_vat": self.foreign_vat_it}
        )
        for fiscal_position in fp_eu | fp_world:
            invoice = self._create_invoice_with_tax(fiscal_position)
            invoice.action_post()
            self.assertEqual(invoice.state, "posted")
            self.assertEqual(invoice.amount_tax, 22.0)

    def test_invoice_with_foreign_taxes_other_group(self):
        """The taxes must belong to the country group of the fiscal position"""
        group = self.env["res.country.group"].create(
            {"name": "Nordics", "country_ids": [Command.set(self.country_dk.ids)]}
        )
        fp_nordics = self.fp_model.create(
            {
                "name": "Nordics",
                "country_group_id": group.id,
                "foreign_vat": self.foreign_vat_it,
            }
        )
        with self.assertRaises(ValidationError):
            self._create_invoice_with_tax(fp_nordics)
