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
