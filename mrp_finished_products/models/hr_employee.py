# -*- coding: utf-8 -*-
# Part of Odoo. See LICENSE file for full copyright and licensing details.


from odoo import _, api, fields, models
from odoo.osv import expression
from odoo.addons.resource.models.utils import Intervals
from odoo.exceptions import UserError


class Employee(models.Model):
    _inherit = "hr.employee"

    
    validate_payment = fields.Boolean()
    is_tailor = fields.Boolean(string='Is Tailor?')
    is_driver = fields.Boolean(string='Is Driver?')
    is_sales_person = fields.Boolean(string='Is Sales Person?')

    @api.model
    def _name_search(self, name='', domain=None, operator='ilike', limit=100, order=None):
        domain = domain or []
        if name:
            domain = ['|', ('name', operator, name), ('pin', operator, name)] + domain
        return super()._name_search(name=name, domain=domain, operator=operator, limit=limit, order=order)