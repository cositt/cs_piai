from odoo.tests.common import TransactionCase, tagged

G_DIR = 'cs_piai.group_cs_direction'
G_PSY = 'cs_piai.group_cs_psychology'
G_SOC = 'cs_piai.group_cs_social'
G_MED = 'cs_piai.group_cs_medical'
G_NUR = 'cs_piai.group_cs_nursing'
G_MON = 'cs_piai.group_cs_monitor'
G_ADM = 'cs_piai.group_cs_admin_staff'

# La medicación (tratamientos, líneas, horas) solo la crea y modifica enfermería (Nacho, 16-dic).
MEDICATION_MODELS = [
    'cs.medical.treatment', 'cs.medical.treatment.line', 'cs.medical.treatment.line.time',
]
# Seguimiento: lo escriben psiquiatría y medicina (y enfermería, que hereda el perfil médico).
FOLLOWUP_MODELS = ['cs.medical.consultation', 'cs.medical.followup', 'cs.medical.history']
MEDICATION_WRITERS = {G_DIR, G_NUR}


@tagged('post_install', '-at_install')
class TestMedicationPermissions(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.users = {
            key: cls._make_user(key.split('.')[-1], [key])
            for key in (G_DIR, G_PSY, G_SOC, G_MED, G_NUR, G_MON, G_ADM)
        }

    @classmethod
    def _make_user(cls, login, group_xmlids):
        groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(g).id for g in group_xmlids]
        return cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test %s' % login, 'login': 'medperm_%s' % login,
            'email': '%s@example.invalid' % login, 'group_ids': [(6, 0, groups)],
        })

    def _has(self, key, model, mode):
        return self.env[model].with_user(self.users[key]).has_access(mode)

    def test_nursing_group_exists_and_inherits_medical_rights(self):
        nursing = self.env.ref(G_NUR)
        self.assertIn(self.env.ref(G_MED), nursing.implied_ids)
        self.assertIn(self.env.ref(G_MED), self.users[G_NUR].all_group_ids)

    def test_only_nursing_and_direction_write_medication(self):
        for model in MEDICATION_MODELS:
            for key in self.users:
                expected = key in MEDICATION_WRITERS
                for mode in ('create', 'write'):
                    self.assertEqual(
                        self._has(key, model, mode), expected,
                        '%s %s: %s' % (model, mode, key))

    def test_doctors_and_psychology_still_read_medication(self):
        for model in MEDICATION_MODELS:
            for key in (G_MED, G_PSY, G_NUR, G_DIR):
                self.assertTrue(self._has(key, model, 'read'), '%s %s' % (model, key))

    def test_doctors_write_follow_up_but_not_medication(self):
        for model in FOLLOWUP_MODELS:
            for mode in ('create', 'write'):
                self.assertTrue(self._has(G_MED, model, mode), '%s %s' % (model, mode))
                self.assertTrue(self._has(G_NUR, model, mode), '%s %s' % (model, mode))

    def test_doctors_read_the_administration_sheet_but_do_not_mark_doses(self):
        self.assertTrue(self._has(G_MED, 'cs.medical.administration', 'read'))
        self.assertFalse(self._has(G_MED, 'cs.medical.administration', 'write'))
        self.assertTrue(self._has(G_NUR, 'cs.medical.administration', 'write'))

    def test_monitors_mark_doses_and_register_prn_but_never_touch_treatments(self):
        self.assertTrue(self._has(G_MON, 'cs.medical.administration', 'write'))
        self.assertTrue(self._has(G_MON, 'cs.medical.prn.rescue', 'create'))
        for model in MEDICATION_MODELS:
            self.assertFalse(self._has(G_MON, model, 'create'), model)
            self.assertFalse(self._has(G_MON, model, 'write'), model)
        self.assertFalse(self._has(G_MON, 'cs.medical.treatment', 'read'))

    def test_only_nursing_writes_the_admission_interview(self):
        for key in (G_DIR, G_NUR):
            self.assertTrue(self._has(key, 'cs.nursing.interview', 'write'), key)
        for key in (G_MED, G_PSY, G_SOC, G_MON, G_ADM):
            self.assertFalse(self._has(key, 'cs.nursing.interview', 'write'), key)
        self.assertTrue(self._has(G_MED, 'cs.nursing.interview', 'read'))

    def test_substances_catalog_is_readable_by_clinical_staff(self):
        for key in (G_MED, G_NUR, G_DIR):
            self.assertTrue(self._has(key, 'cs.medical.test.substance', 'read'), key)
        self.assertTrue(self._has(G_MED, 'cs.medical.test.substance', 'create'))


@tagged('post_install', '-at_install')
class TestMedicationHistoryVisibility(TestMedicationPermissions):
    """El bloque «Historial de medicación» solo lo ven quienes leen líneas de tratamiento."""

    def _form_arch(self, key):
        return self.env['cs.resident'].with_user(self.users[key]).get_view(view_type='form')['arch']

    def test_history_block_hidden_without_treatment_line_access(self):
        for key in (G_SOC, G_MON, G_ADM):
            self.assertNotIn('medication_history_line_ids', self._form_arch(key), key)

    def test_history_block_visible_with_treatment_line_access(self):
        for key in (G_DIR, G_PSY, G_MED, G_NUR):
            self.assertIn('medication_history_line_ids', self._form_arch(key), key)
