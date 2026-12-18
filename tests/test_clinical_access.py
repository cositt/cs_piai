from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged

G_DIR = 'cs_piai.group_cs_direction'
G_PSY = 'cs_piai.group_cs_psychology'
G_SOC = 'cs_piai.group_cs_social'
G_MED = 'cs_piai.group_cs_medical'
G_MON = 'cs_piai.group_cs_monitor'
G_ADM = 'cs_piai.group_cs_admin_staff'

PSYCHOLOGY_MODELS = ['cs.psychology.session', 'cs.initial.assessment']
FAMILY_CALL_MODEL = 'cs.family.call'
MEDICAL_MODELS = [
    'cs.medical.consultation', 'cs.prescription', 'cs.prescription.line',
    'cs.medical.history', 'cs.medical.rescue', 'cs.medical.analgesia',
    'cs.medical.clinic.test',
]
# Psicología ve los tratamientos en la ficha, solo lectura (Nacho, 15-16 dic).
TREATMENT_MODELS = ['cs.medical.treatment', 'cs.medical.treatment.line.time']
# "Si precisa": las monitoras solo ven y registran lo que la pauta les permite (ticket 9-dic).
PRN_MODELS = ['cs.medical.prn.rescue', 'cs.medical.followup']
TREATMENT_LINE_MODEL = 'cs.medical.treatment.line'
INTERVIEW_MODEL = 'cs.nursing.interview'
ADMINISTRATION_MODEL = 'cs.medical.administration'
SOCIAL_MODELS = ['cs.social.session', 'cs.social.report', 'cs.social.procedure']
PIAI_CLINICAL_MODELS = ['cs.piai.assessment', 'cs.piai.evolution']

# modelos -> grupos que SÍ acceden (lectura)
MATRIX = {
    tuple(PSYCHOLOGY_MODELS): {G_DIR, G_PSY, G_MED},
    # Las monitoras registran las llamadas a la familia (aviso al terapeuta, ticket 18-nov).
    (FAMILY_CALL_MODEL,): {G_DIR, G_PSY, G_MED, G_MON},
    tuple(MEDICAL_MODELS): {G_DIR, G_MED},
    tuple(TREATMENT_MODELS): {G_DIR, G_MED, G_PSY},
    (TREATMENT_LINE_MODEL,): {G_DIR, G_MED, G_MON, G_PSY},
    # Hoja de administración de medicación: la marcan también las monitoras (ticket 9-dic).
    (ADMINISTRATION_MODEL,): {G_DIR, G_MED, G_MON},
    ('cs.medical.administration.slot',): {G_DIR, G_MED, G_MON},
    tuple(PRN_MODELS): {G_DIR, G_MED, G_MON},
    tuple(TREATMENT_MODELS): {G_DIR, G_MED, G_PSY},
    ('cs.medical.treatment.line',): {G_DIR, G_MED, G_MON, G_PSY},
    # Entrevista de ingreso: la rellena enfermería; psicología y trabajo social la consultan.
    (INTERVIEW_MODEL,): {G_DIR, G_MED, G_PSY, G_SOC},
    ('cs.social.session', 'cs.social.report'): {G_DIR, G_SOC},
    # Gestiones y sus documentos: todos los perfiles leen; solo Trabajo Social y Dirección escriben (17-dic).
    ('cs.social.procedure',): {G_DIR, G_SOC, G_PSY, G_MED, G_MON, G_ADM},
    tuple(PIAI_CLINICAL_MODELS): {G_DIR, G_PSY, G_SOC, G_MED, G_MON},
}
ALL_GROUPS = [G_DIR, G_PSY, G_SOC, G_MED, G_MON, G_ADM]


@tagged('post_install', '-at_install')
class TestClinicalAccess(TransactionCase):
    """Cada área clínica solo la ven los grupos acordados con el cliente (4-dic-2026)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.users = {}
        for xmlid in ALL_GROUPS:
            cls.users[xmlid] = cls._make_user(xmlid.split('.')[-1], [xmlid])
        cls.users['nogroup'] = cls._make_user('nogroup', [])
        cls.residence = cls.env['cs.residence'].create({'name': 'Residencia Permisos', 'code': 'PRM'})
        cls.resident = cls.env['cs.resident'].create({
            'name': 'Residente Permisos',
            'dni': '00000077T',
            'fecha_nacimiento': '1980-01-01',
            'residence_id': cls.residence.id,
        })

    @classmethod
    def _make_user(cls, login, group_xmlids):
        groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(g).id for g in group_xmlids]
        return cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Test %s' % login,
            'login': 'perm_%s' % login,
            'email': '%s@example.invalid' % login,
            'group_ids': [(6, 0, groups)],
        })

    def _can_read(self, user, model):
        return self.env[model].with_user(user).has_access('read')

    # ── Matriz de acceso por modelo ────────────────────────────────────────
    def test_access_matrix(self):
        for models, allowed in MATRIX.items():
            for model in models:
                for key, user in self.users.items():
                    expected = key in allowed
                    self.assertEqual(
                        self._can_read(user, model), expected,
                        '%s: %s should %shave read access' % (model, key, '' if expected else 'NOT '),
                    )

    def test_psychology_reads_but_does_not_change_treatments(self):
        for model in TREATMENT_MODELS + ['cs.medical.treatment.line']:
            Model = self.env[model].with_user(self.users[G_PSY])
            self.assertTrue(Model.has_access('read'), model)
            self.assertFalse(Model.has_access('write'), model)
            self.assertFalse(Model.has_access('create'), model)

    def test_psychology_sees_every_treatment_line(self):
        allowed, nurse_only, fixed = self._prn_fixture()
        seen = self.env['cs.medical.treatment.line'].with_user(self.users[G_PSY]).search(
            [('id', 'in', (allowed | nurse_only | fixed).ids)])
        self.assertEqual(seen, allowed | nurse_only | fixed)

    def test_resident_form_opens_for_a_monitor_without_the_interview(self):
        resident = self.resident.with_user(self.users[G_MON])
        self.assertFalse(resident.nursing_interview_id)

    def test_monitor_can_register_family_call(self):
        Call = self.env[FAMILY_CALL_MODEL].with_user(self.users[G_MON])
        self.assertTrue(Call.has_access('create'))
        self.assertFalse(Call.has_access('unlink'))

    def test_monitor_can_mark_but_not_create_or_delete_administration(self):
        Admin = self.env[ADMINISTRATION_MODEL].with_user(self.users[G_MON])
        self.assertTrue(Admin.has_access('write'))
        self.assertFalse(Admin.has_access('create'))
        self.assertFalse(Admin.has_access('unlink'))

    def test_monitor_marks_a_dose_without_seeing_the_clinical_record(self):
        worker = self.env['cs.worker'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Monitora Hoja'}).id,
            'job_title': 'cuidador',
        })
        toma = self.env[ADMINISTRATION_MODEL].create({
            'resident_id': self.resident.id, 'medication_name': 'Sertralina 50 mg',
            'scheduled_datetime': '2026-12-14 07:00:00',
        })
        monitor = self.users[G_MON]
        toma.with_user(monitor).action_give(given_by=worker)
        self.assertEqual(toma.state, 'given')
        self.assertFalse(self.env['cs.medical.consultation'].with_user(monitor).has_access('read'))

    def _prn_fixture(self):
        treatment = self.env['cs.medical.treatment'].create({
            'resident_id': self.resident.id, 'title': 'Pauta PRN', 'treatment_type': 'farmacologico',
            'state': 'active',
        })
        Line = self.env['cs.medical.treatment.line']
        allowed = Line.create({
            'treatment_id': treatment.id, 'description': 'Paracetamol 1 g', 'is_prn': True,
            'prn_monitor_allowed': True, 'prn_max_doses': 3,
        })
        nurse_only = Line.create({
            'treatment_id': treatment.id, 'description': 'Lorazepam 1 mg', 'is_prn': True,
        })
        fixed = Line.create({'treatment_id': treatment.id, 'description': 'Sertralina 50 mg'})
        return allowed, nurse_only, fixed

    def test_monitor_sees_only_prn_lines_they_may_give(self):
        allowed, nurse_only, fixed = self._prn_fixture()
        seen = self.env['cs.medical.treatment.line'].with_user(self.users[G_MON]).search(
            [('id', 'in', (allowed | nurse_only | fixed).ids)])
        self.assertEqual(seen, allowed)

    def test_monitor_registers_only_allowed_prn(self):
        allowed, nurse_only, _fixed = self._prn_fixture()
        Rescue = self.env['cs.medical.prn.rescue'].with_user(self.users[G_MON])
        worker = self.env['cs.worker'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Monitora PRN'}).id,
            'job_title': 'cuidador',
        })
        rescue = Rescue.create({
            'resident_id': self.resident.id, 'line_id': allowed.id, 'professional_id': worker.id,
        })
        self.assertEqual(rescue.medication_name, 'Paracetamol 1 g')
        with self.assertRaises(AccessError):
            Rescue.create({
                'resident_id': self.resident.id, 'line_id': nurse_only.id, 'professional_id': worker.id,
                'medication_name': 'x', 'dose': 'x', 'reason': 'x',
            })

    def test_monitor_does_not_see_rescues_of_nurse_only_prn(self):
        allowed, nurse_only, _fixed = self._prn_fixture()
        Rescue = self.env['cs.medical.prn.rescue']
        base = {'resident_id': self.resident.id, 'medication_name': 'x', 'dose': 'x', 'reason': 'x'}
        visible = Rescue.create(dict(base, line_id=allowed.id))
        hidden = Rescue.create(dict(base, line_id=nurse_only.id))
        seen = Rescue.with_user(self.users[G_MON]).search([('id', 'in', (visible | hidden).ids)])
        self.assertEqual(seen, visible)

    def test_user_in_medical_and_monitor_groups_still_sees_all_prn(self):
        allowed, nurse_only, _fixed = self._prn_fixture()
        both = self._make_user('both', [G_MED, G_MON])
        seen = self.env['cs.medical.treatment.line'].with_user(both).search(
            [('id', 'in', (allowed | nurse_only).ids)])
        self.assertEqual(seen, allowed | nurse_only)

    def test_monitor_sees_only_external_appointments(self):
        Followup = self.env['cs.medical.followup']
        base = {'resident_id': self.resident.id}
        visit = Followup.create(dict(base, title='Cardiología', is_external_appointment=True,
                                     appointment_datetime='2026-12-15 08:30:00'))
        plain = Followup.create(dict(base, title='Revisión interna'))
        seen = Followup.with_user(self.users[G_MON]).search([('id', 'in', (visit | plain).ids)])
        self.assertEqual(seen, visit)

    def test_monitor_menu_keeps_the_sheet_and_hides_the_clinical_record(self):
        menus = self.env['ir.ui.menu'].with_user(self.users[G_MON])._visible_menu_ids()
        visible = set(self.env['ir.ui.menu'].browse(menus).mapped('name'))
        self.assertIn('Hoja de administración', visible)
        self.assertNotIn('Consultas Médicas', visible)
        self.assertNotIn('Historia clínica (básica)', visible)

    def test_medical_group_manages_administration(self):
        # Perfil único Médico/Enfermería hasta que se separe Enfermería (aplazado, pendiente de coste).
        Admin = self.env[ADMINISTRATION_MODEL].with_user(self.users[G_MED])
        self.assertTrue(Admin.has_access('create'))
        self.assertTrue(Admin.has_access('write'))

    def test_direction_can_delete_clinical_psychology(self):
        user = self.users[G_DIR]
        self.assertTrue(self.env['cs.psychology.session'].with_user(user).has_access('unlink'))

    def test_psychology_group_can_write_sessions(self):
        user = self.users[G_PSY]
        Session = self.env['cs.psychology.session'].with_user(user)
        self.assertTrue(Session.has_access('create'))
        self.assertTrue(Session.has_access('write'))

    def test_medical_group_can_write_psychology(self):
        # Psiquiatría y medicina ven todo lo de psicología.
        Session = self.env['cs.psychology.session'].with_user(self.users[G_MED])
        self.assertTrue(Session.has_access('write'))

    # ── La ficha del residente no debe romper a quien no ve lo clínico ─────
    def _read_resident_all_fields(self, user):
        resident = self.resident.with_user(user)
        clinical = set(PSYCHOLOGY_MODELS + [FAMILY_CALL_MODEL] + MEDICAL_MODELS + SOCIAL_MODELS + PIAI_CLINICAL_MODELS)
        names = [
            n for n, f in resident._fields.items()
            if (f.comodel_name in clinical or n.endswith('_count') or n.startswith('last_'))
            and (not f.groups or resident.env.user.has_group(f.groups))
        ]
        return resident.read(names)

    def test_resident_form_readable_for_every_group(self):
        for key, user in self.users.items():
            try:
                self._read_resident_all_fields(user)
            except AccessError as exc:
                self.fail('Resident read as %s raised AccessError: %s' % (key, exc))

    def test_resident_counts_do_not_leak_to_non_clinical(self):
        self.env['cs.psychology.session'].create({
            'resident_id': self.resident.id,
        })
        admin_staff = self.resident.with_user(self.users[G_ADM])
        self.assertEqual(admin_staff.psychology_session_count, 0)
        psy = self.resident.with_user(self.users[G_PSY])
        self.assertEqual(psy.psychology_session_count, 1)

    # ── PIAI: Administración y psicología abren el PIAI sin errores ────────
    def test_piai_form_readable_for_every_group(self):
        piai = self.env['cs.piai'].create({'resident_id': self.resident.id, 'therapeutic_phase': 'evaluacion'})
        for key, user in self.users.items():
            piai_u = piai.with_user(user)
            try:
                piai_u.read([
                    'name', 'medical_consultation_count', 'prescription_count', 'rescue_count',
                    'psychology_session_count', 'family_call_count',
                    'medical_consultation_ids', 'psychology_session_ids',
                ])
            except AccessError as exc:
                self.fail('PIAI read as %s raised AccessError: %s' % (key, exc))

    def test_piai_counts_respect_access(self):
        self.env['cs.psychology.session'].create({'resident_id': self.resident.id})
        piai = self.env['cs.piai'].create({'resident_id': self.resident.id, 'therapeutic_phase': 'evaluacion'})
        self.assertEqual(piai.with_user(self.users[G_ADM]).psychology_session_count, 0)
        self.assertEqual(piai.with_user(self.users[G_PSY]).psychology_session_count, 1)

    # ── Admisión: Administración la abre aunque tenga consulta/evaluación enlazadas ──
    def test_admission_form_readable_for_admin_staff(self):
        worker = self.env['cs.worker'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Medico Permisos'}).id,
            'job_title': 'médico',
        })
        consultation = self.env['cs.medical.consultation'].create({
            'resident_id': self.resident.id, 'medical_professional_id': worker.id,
        })
        assessment = self.env['cs.initial.assessment'].create({'resident_id': self.resident.id})
        admission = self.env['cs.admission.process'].create({
            'resident_id': self.resident.id,
            'medical_consultation_id': consultation.id,
            'initial_assessment_id': assessment.id,
        })
        user = self.users[G_ADM]
        data = admission.with_user(user).web_read({
            'medical_consultation_id': {'fields': {'display_name': {}}},
            'initial_assessment_id': {'fields': {'display_name': {}}},
        })
        self.assertTrue(data)
