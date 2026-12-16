from lxml import etree

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, tagged

G_DIR = 'cs_piai.group_cs_direction'
G_PSY = 'cs_piai.group_cs_psychology'
G_SOC = 'cs_piai.group_cs_social'
G_MED = 'cs_piai.group_cs_medical'
G_MON = 'cs_piai.group_cs_monitor'
G_ADM = 'cs_piai.group_cs_admin_staff'
FORM_GROUPS = [G_DIR, G_PSY, G_SOC, G_MED, G_MON, G_ADM]
# Datos médicos: solo Dirección y Médico/Psiquiatría (acordado con el cliente el 4-dic).
# Historial de medicación: campo de la entrega 18-dic (cs_medical_care 1.6.0), aún no en prod.
PENDING_DELIVERY_FIELDS = ('medication_history_line_ids',)
MEDICAL_BLOCK_FIELDS = ('prescription_ids', 'medical_rescue_ids')


@tagged('post_install', '-at_install')
class TestResidentFormAccess(TransactionCase):
    """Todos los perfiles abren la ficha de Residentes sin AccessError (ticket 16-dic)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.resident = cls.env['cs.resident'].create({
            'name': 'Residente Ficha Acceso',
            'dni': '00000088T',
            'fecha_nacimiento': '1980-01-01',
            'residence_id': cls.env['cs.residence'].create({'name': 'Residencia Ficha', 'code': 'FCH'}).id,
        })
        cls.view = cls.env.ref('cs_resident.resident_view_form')

    def _user(self, xmlid):
        return self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Ficha %s' % xmlid,
            'login': 'ficha_%s' % xmlid.split('.')[-1],
            'email': 'ficha_%s@example.invalid' % xmlid.split('.')[-1],
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref(xmlid).id])],
        })

    def _form_fields(self, user):
        view = self.env['cs.resident'].with_user(user).get_view(self.view.id, 'form')
        arch = etree.fromstring(view['arch'].encode())
        # Solo los campos que el cliente web pide de verdad (los de la propia ficha, no de sublistas).
        return {n.get('name') for n in arch.xpath('//field[not(ancestor::field)]')}

    def test_form_fields_readable_by_every_profile(self):
        for xmlid in FORM_GROUPS:
            user = self._user(xmlid)
            resident = self.resident.with_user(user)
            for name in self._form_fields(user) - set(PENDING_DELIVERY_FIELDS):
                with self.subTest(group=xmlid, field=name):
                    try:
                        resident.read([name])
                    except AccessError as err:
                        self.fail('%s no puede leer %s: %s' % (xmlid, name, err))

    def test_medical_blocks_only_for_direction_and_medical(self):
        for xmlid in FORM_GROUPS:
            fields = self._form_fields(self._user(xmlid))
            with self.subTest(group=xmlid):
                for name in MEDICAL_BLOCK_FIELDS:
                    if xmlid in (G_DIR, G_MED):
                        self.assertIn(name, fields)
                    else:
                        self.assertNotIn(name, fields)
