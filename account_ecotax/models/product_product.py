# Copyright 2021 Camptocamp
#   @author Silvio Gregorini <silvio.gregorini@camptocamp.com>
# Copyright 2023 Akretion (http://www.akretion.com)
# #   @author Mourad EL HADJ MIMOUNE <mourad.elhadj.mimoune@akretion.com>
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

from odoo import api, fields, models
from odoo.fields import Domain


class ProductProduct(models.Model):
    _inherit = "product.product"

    additional_ecotax_line_product_ids = fields.One2many(
        "ecotax.line.product",
        "product_id",
        string="Additional Ecotax Lines",
        copy=True,
        domain="[('id', 'not in', ecotax_line_product_ids)]",
    )
    all_ecotax_line_product_ids = fields.One2many(
        "ecotax.line.product",
        compute="_compute_all_ecotax_line_product_ids",
        search="_search_all_ecotax_line_product_ids",
        string="All Ecotax Lines",
        help="Contain all ecotaxs classification defined in product template"
        "and the additionnal.\n"
        "ecotaxs defined in product variant. For more details"
        "see the product variant accounting tab",
    )
    ecotax_amount = fields.Float(
        digits="Ecotax",
        compute="_compute_product_ecotax",
        store=True,
        help="Ecotax Amount computed form all ecotax line classification",
    )
    fixed_ecotax = fields.Float(
        compute="_compute_product_ecotax",
        store=True,
        help="Fixed ecotax of the Ecotax Classification",
    )
    weight_based_ecotax = fields.Float(
        compute="_compute_product_ecotax",
        store=True,
        help="Ecotax value :\nproduct weight * ecotax coef of Ecotax Classification",
    )

    @api.depends("ecotax_line_product_ids", "additional_ecotax_line_product_ids")
    def _compute_all_ecotax_line_product_ids(self):
        for product in self:
            product.all_ecotax_line_product_ids = (
                product.ecotax_line_product_ids
                | product.additional_ecotax_line_product_ids
            )

    def _search_all_ecotax_line_product_ids(self, operator, operand):
        if operator in Domain.NEGATIVE_OPERATORS and operand:
            return Domain.AND(
                [
                    Domain("ecotax_line_product_ids", operator, operand),
                    Domain("additional_ecotax_line_product_ids", operator, operand),
                ]
            )
        return Domain.OR(
            [
                Domain("ecotax_line_product_ids", operator, operand),
                Domain("additional_ecotax_line_product_ids", operator, operand),
            ]
        )

    @api.depends(
        "all_ecotax_line_product_ids",
        "all_ecotax_line_product_ids.classification_id",
        "all_ecotax_line_product_ids.classification_id.ecotax_type",
        "all_ecotax_line_product_ids.classification_id.ecotax_coef",
        "all_ecotax_line_product_ids.classification_id.default_fixed_ecotax",
        "all_ecotax_line_product_ids.force_amount",
        "weight",
    )
    def _compute_product_ecotax(self):
        for product in self:
            (
                fixed_ecotax,
                weight_based_ecotax,
            ) = product._get_ecotax_amounts_from_classification(
                product.all_ecotax_line_product_ids
            )
            product.fixed_ecotax = fixed_ecotax
            product.weight_based_ecotax = weight_based_ecotax
            product.ecotax_amount = fixed_ecotax + weight_based_ecotax

    def _get_ecotax_amounts_from_classification(self, ecotax_lines):
        self.ensure_one()
        weight_based_ecotax = 0.0
        fixed_ecotax = 0.0
        for ecotaxline_prod in ecotax_lines:
            ecotax_cls = ecotaxline_prod.classification_id
            if ecotax_cls.ecotax_type == "weight_based":
                # Recompute ecotaxe amount
                # because product weight can be different for variant
                amount = ecotax_cls.ecotax_coef * (
                    self.weight or self.product_tmpl_id.weight or 0.0
                )
                if ecotaxline_prod.force_amount:
                    amount = ecotaxline_prod.force_amount
                weight_based_ecotax += amount
            else:
                fixed_ecotax += ecotaxline_prod.amount
        return fixed_ecotax, weight_based_ecotax

    def _get_country_eligible_classification(self, country):
        self and self.ensure_one()
        return self.all_ecotax_line_product_ids.filtered(
            lambda line: (
                not line.country_ids or (country and country in line.country_ids)
            )
        )
