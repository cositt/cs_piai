import logging
from datetime import timedelta
from odoo import models, fields, _

_logger = logging.getLogger(__name__)


class AdmissionProcessPiai(models.Model):
    _inherit = 'cs.admission.process'

    def _close_admission(self):
        super()._close_admission()
        for rec in self:
            if not rec.resident_id:
                continue
            existing = self.env['cs.piai'].sudo().search([
                ('resident_id', '=', rec.resident_id.id),
                ('state', 'not in', [
                    'closed_discharge', 'closed_voluntary',
                    'closed_referral', 'closed_expulsion',
                ]),
            ], limit=1)
            if existing:
                continue
            today = fields.Date.context_today(self)
            piai = self.env['cs.piai'].sudo().create({
                'resident_id': rec.resident_id.id,
                'therapeutic_phase': 'acogida',
                'date_elaboration': today,
                'date_next_review': today + timedelta(days=30),
            })
            rec.message_post(
                body=_('PIAI borrador creado automáticamente: %s') % piai.name
            )
            _logger.info('PIAI draft %s created for resident %s', piai.name, rec.resident_id.name)
        self._schedule_clinical_tasks()

    def _clinical_task_users(self):
        """Users of Médico/Enfermería and Psicología (each one once)."""
        users = self.env['res.users']
        for xmlid in ('cs_piai.group_cs_medical', 'cs_piai.group_cs_psychology'):
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                users |= group.sudo().user_ids.filtered(lambda u: u.active and not u.share)
        return users

    def _schedule_clinical_tasks(self):
        """Administración closes the admission without the clinical steps: the clinical
        departments get a task on the resident to complete their part."""
        users = self._clinical_task_users()
        if not users:
            return
        for rec in self.filtered('resident_id'):
            for user in users:
                rec.resident_id.sudo().activity_schedule(
                    'mail.mail_activity_data_todo',
                    user_id=user.id,
                    summary=_('Completar la parte clínica de %s', rec.resident_id.name),
                    note=_('Nuevo ingreso: la admisión %s se ha completado sin los pasos clínicos '
                           '(médico, psicología, enfermería). Completadlos desde la ficha del '
                           'residente.', rec.name),
                )
