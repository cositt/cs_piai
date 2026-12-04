from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestAdmissionByAdministration(TransactionCase):
    """Administración (grupo PIAI - Administración) da de alta al residente sin rellenar
    los pasos clínicos (Médico, Psicología, Enfermería)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups = [cls.env.ref(x).id for x in (
            # Perfil real del usuario de Administración en prod (id 15).
            'base.group_user', 'cs_piai.group_cs_admin_staff', 'account.group_account_manager',
            'sales_team.group_sale_manager', 'cs_purse_pocket.group_wallet_admin',
            'cs_purse_pocket.group_wallet_operator',
        )]
        cls.admin_user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Administración Test', 'login': 'adm_circuito', 'email': 'adm@example.invalid',
            'group_ids': [(6, 0, groups)],
        })
        cls.residence = cls.env['cs.residence'].create({'name': 'Residencia Circuito', 'code': 'CIR'})

    def _admission(self):
        return self.env['cs.admission.process'].with_user(self.admin_user).create({
            'full_name': 'Paciente Circuito',
            'dni': '12345678Z',
            'fecha_nacimiento': '1980-01-01',
            'residence_id': self.residence.id,
        })

    def test_close_admission_without_clinical_steps(self):
        adm = self._admission()
        for _i in range(8):
            if adm.state == 'done':
                break
            adm.action_next_step()
        self.assertEqual(adm.state, 'done')
        self.assertTrue(adm.resident_id)
        self.assertTrue(self.env['cs.piai'].search([('resident_id', '=', adm.resident_id.id)]))

    def _form_arch(self, user):
        return self.env['cs.admission.process'].with_user(user).get_view(view_type='form')['arch']

    def test_clinical_buttons_hidden_for_administration_only(self):
        arch = self._form_arch(self.admin_user)
        for name in ('action_new_medical_consultation', 'action_create_initial_assessment',
                     'action_open_medical'):
            self.assertNotIn(name, arch)

    def _user_with(self, login, group_xmlid):
        groups = [self.env.ref(x).id for x in ('base.group_user', group_xmlid)]
        return self.env['res.users'].with_context(no_reset_password=True).create({
            'name': login, 'login': login, 'email': '%s@example.invalid' % login,
            'group_ids': [(6, 0, groups)],
        })

    def test_assessment_button_visible_for_psychology(self):
        arch = self._form_arch(self._user_with('psy_circuito', 'cs_piai.group_cs_psychology'))
        self.assertIn('action_create_initial_assessment', arch)

    def test_consultation_button_visible_for_medical(self):
        arch = self._form_arch(self._user_with('med_circuito', 'cs_piai.group_cs_medical'))
        self.assertIn('action_new_medical_consultation', arch)
        self.assertIn('action_create_initial_assessment', arch)

    # ── Tarea «Completar la parte clínica» al cerrar la admisión ───────────
    def _close(self):
        adm = self._admission()
        for _i in range(8):
            if adm.state == 'done':
                break
            adm.action_next_step()
        return adm

    def _activities(self, resident):
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', 'cs.resident'), ('res_id', '=', resident.id),
        ])

    def test_closing_creates_clinical_task_for_medical_and_psychology(self):
        med = self._user_with('med_tarea', 'cs_piai.group_cs_medical')
        psy = self._user_with('psy_tarea', 'cs_piai.group_cs_psychology')
        mon = self._user_with('mon_tarea', 'cs_piai.group_cs_monitor')
        adm = self._close()
        acts = self._activities(adm.resident_id)
        self.assertLessEqual(med | psy, acts.mapped('user_id'))
        self.assertNotIn(mon, acts.mapped('user_id'))
        self.assertNotIn(self.admin_user, acts.mapped('user_id'))
        for act in acts:
            self.assertIn('Completar la parte clínica', act.summary)
            self.assertIn('Paciente Circuito', act.summary)

    def test_user_in_both_groups_gets_one_task(self):
        both = self._user_with('both_tarea', 'cs_piai.group_cs_medical')
        both.write({'group_ids': [(4, self.env.ref('cs_piai.group_cs_psychology').id)]})
        adm = self._close()
        acts = self._activities(adm.resident_id).filtered(lambda a: a.user_id == both)
        self.assertEqual(len(acts), 1)
