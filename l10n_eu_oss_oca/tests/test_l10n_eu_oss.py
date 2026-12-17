# Copyright 2021 Valentin Vinagre <valentin.vinagre@sygel.es>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import Command
from odoo.exceptions import ValidationError

from odoo.addons.base.tests.common import BaseCommon


class TestL10nEuOss(BaseCommon):
    _test_user_groups = (
        "base.group_user",
        "base.group_partner_manager",
        "account.group_account_manager",
    )

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # MODELS
        cls.oss_wizard = cls.env["l10n.eu.oss.wizard"]
        cls.res_country = cls.env["res.country"]
        cls.account_tax = cls.env["account.tax"]
        cls.account_fiscal_position = cls.env["account.fiscal.position"]
        # INSTANCES
        # Company
        cls.company_main = cls.env.ref("base.main_company")
        cls.company_main.account_fiscal_country_id = cls.env.ref("base.es")
        # Oss tax rate
        cls.oss_tax_rate_fr = cls.env.ref("l10n_eu_oss_oca.oss_eu_rate_fr")
        # Country
        cls.country_fr = cls.env.ref("base.fr")

        tax_groups = cls.env["account.tax.group"].create(
            {
                "name": "TEST TAX",
                "country_id": cls.country_fr.id,
                "company_id": cls.company_main.id,
            }
        )
        # Sale Taxes
        tax_vals = {
            "name": "general tax",
            "amount": 20.0,
            "type_tax_use": "sale",
            "amount_type": "percent",
            "company_id": cls.company_main.id,
            "country_id": cls.country_fr.id,
            "tax_group_id": tax_groups and tax_groups.id,
        }
        cls.general_tax = cls.account_tax.create(tax_vals)
        tax_vals.update({"name": "reduced tax", "amount": 10.0})
        cls.reduced_tax = cls.account_tax.create(tax_vals)
        tax_vals.update({"name": "superreduced tax", "amount": 5.0})
        cls.superreduced_tax = cls.account_tax.create(tax_vals)
        tax_vals.update({"name": "second superreduced tax", "amount": 2.0})
        cls.second_superreduced_tax = cls.account_tax.create(tax_vals)

        cls.account = cls.env["account.account"].create(
            {
                "name": "Test Account",
                "code": "TEST",
                "account_type": "income",
                "company_ids": [Command.set([cls.company_main.id])],
            }
        )
        cls.journal = cls.env["account.journal"].create(
            {
                "name": "Test Journal",
                "type": "sale",
                "code": "TEST",
                "company_id": cls.company_main.id,
                "default_account_id": cls.account.id,
            }
        )

    def _default_todo_country_ids(self):
        eu_country_group = self.env.ref("base.europe", raise_if_not_found=False)
        eu_fiscal = self.env["account.fiscal.position"].search(
            [
                ("country_id", "in", eu_country_group.country_ids.ids),
                ("vat_required", "=", False),
                ("auto_apply", "=", True),
                ("company_id", "=", self.company_main.id),
                ("fiscal_position_type", "=", "b2c"),
            ]
        )
        return (
            eu_country_group.country_ids
            - eu_fiscal.mapped("country_id")
            - self.company_main.country_id
        )

    @classmethod
    def _oss_wizard_create(cls, extra_vals):
        vals = cls.oss_wizard.default_get(list(cls.oss_wizard.fields_get()))
        vals.update(extra_vals)
        oss_wizard_id = cls.oss_wizard.create(vals)
        return oss_wizard_id

    def _fpos_search(self, country_id):
        return self.account_fiscal_position.search(
            [
                ("country_id", "=", country_id),
                ("vat_required", "=", False),
                ("auto_apply", "=", True),
                ("company_id", "=", self.company_main.id),
                ("fiscal_position_type", "=", "b2c"),
            ]
        )

    def _tax_search(self, country_id, amount):
        return self.account_tax.search(
            [
                ("amount", "=", amount),
                ("type_tax_use", "=", "sale"),
                ("oss_country_id", "=", country_id),
                ("company_id", "=", self.company_main.id),
            ]
        )

    def test_01(self):
        wizard_vals = {
            "company_id": self.company_main.id,
            "general_tax": self.general_tax.id,
            "reduced_tax": self.reduced_tax.id,
            "superreduced_tax": self.superreduced_tax.id,
            "second_superreduced_tax": self.second_superreduced_tax.id,
            "price_include_tax": True,
        }
        wizard = self._oss_wizard_create(wizard_vals)
        self.assertEqual(wizard.todo_country_ids, self._default_todo_country_ids())
        self.assertEqual(wizard.done_country_ids, self.res_country)
        wizard.todo_country_ids = [Command.set([self.country_fr.id])]
        wizard.generate_eu_oss_taxes()
        fpos_id = self._fpos_search(self.country_fr.id)
        dest_tax = fpos_id.tax_ids[0]
        self.assertEqual(len(fpos_id.tax_ids), 4)
        self.assertTrue(dest_tax.price_include)
        self.assertEqual(
            fpos_id.tax_map[str(self.general_tax.id)],
            [dest_tax.id],
        )
        self.assertEqual(
            fpos_id.tax_ids[0].amount,
            self.oss_tax_rate_fr.general_rate,
        )
        # Change amount in one tax and relaunch wizard
        original_amount = self.oss_tax_rate_fr.general_rate
        self.oss_tax_rate_fr.general_rate = 19.9
        wizard = self._oss_wizard_create(wizard_vals)
        self.assertEqual(
            wizard.todo_country_ids, self._default_todo_country_ids() - self.country_fr
        )
        self.assertEqual(wizard.done_country_ids, self.country_fr)
        wizard.todo_country_ids = [Command.set([self.country_fr.id])]
        wizard.generate_eu_oss_taxes()
        self.assertEqual(len(fpos_id.tax_ids), 4)
        self.assertIn(19.9, fpos_id.tax_ids.mapped("amount"))
        self.assertEqual(fpos_id.tax_ids[0].amount, 19.9)
        original_tax = self._tax_search(self.country_fr.id, original_amount)
        self.assertTrue(original_tax)

    def test_02(self):
        wizard_vals = {
            "company_id": self.company_main.id,
            "general_tax": self.general_tax.id,
        }
        wizard = self._oss_wizard_create(wizard_vals)
        self.assertEqual(wizard.todo_country_ids, self._default_todo_country_ids())
        self.assertEqual(wizard.done_country_ids, self.res_country)
        wizard.todo_country_ids = [Command.set([self.country_fr.id])]
        wizard.generate_eu_oss_taxes()
        partner = self.env["res.partner"].create(
            {"name": "Customer", "country_id": self.country_fr.id}
        )
        fiscal_position_id = self.env["account.fiscal.position"]._get_fiscal_position(
            partner
        )
        move = self.env["account.move"].create(
            [
                {
                    "move_type": "out_invoice",
                    "partner_id": partner.id,
                    "fiscal_position_id": fiscal_position_id.id,
                }
            ]
        )
        self.assertEqual(move.tax_country_id, move.company_id.account_fiscal_country_id)

    def test_missing_europe_group(self):
        self.env["ir.model.data"].sudo().search(
            [("module", "=", "base"), ("name", "=", "europe")]
        ).unlink()
        with self.assertRaises(ValidationError):
            self.oss_wizard._get_eu_res_country_group()

    def test_relaunch_reuses_taxes(self):
        """Launching the wizard again for a country does not duplicate taxes, tax
        groups or fiscal positions."""
        wizard_vals = {
            "company_id": self.company_main.id,
            "general_tax": self.general_tax.id,
            "reduced_tax": self.reduced_tax.id,
        }
        for _i in range(2):
            wizard = self._oss_wizard_create(wizard_vals)
            wizard.todo_country_ids = [Command.set([self.country_fr.id])]
            wizard.generate_eu_oss_taxes()
            fpos = self._fpos_search(self.country_fr.id)
            self.assertEqual(len(fpos), 1)
            self.assertEqual(sorted(fpos.tax_ids.mapped("amount")), [10.0, 20.0])
            self.assertEqual(
                self.account_tax.search_count(
                    [("oss_country_id", "=", self.country_fr.id)]
                ),
                2,
            )

    def test_invoice_gets_oss_tax(self):
        """The product tax is replaced by the one of the customer country."""
        wizard = self._oss_wizard_create(
            {"company_id": self.company_main.id, "general_tax": self.general_tax.id}
        )
        country_de = self.env.ref("base.de")
        wizard.todo_country_ids = [Command.set(country_de.ids)]
        wizard.generate_eu_oss_taxes()
        fpos = self._fpos_search(country_de.id)
        self.assertTrue(fpos.oss_oca)
        tax = fpos.map_tax(self.general_tax)
        self.assertEqual(tax.oss_country_id, country_de)
        self.assertEqual(tax.amount, 19)
