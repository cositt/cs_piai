from odoo.tests.common import TransactionCase

from .test_cs_piai import TestCsPiai


class TestFamilyPlanAreas(TestCsPiai):
    """El plan familiar y social tiene un apartado por profesional."""

    def test_education_and_social_work_texts_are_independent(self):
        piai = self._make_piai()
        plan = self.env['cs.piai.family.plan'].create({
            'piai_id': piai.id,
            'social_education_plan': 'Texto educación social',
            'social_work_plan': 'Texto trabajo social',
        })
        self.assertEqual(plan.social_education_plan, 'Texto educación social')
        self.assertEqual(plan.social_work_plan, 'Texto trabajo social')
        plan.social_work_plan = 'Otro texto TS'
        self.assertEqual(plan.social_education_plan, 'Texto educación social')

    def test_form_view_shows_both_areas(self):
        arch = self.env['cs.piai.family.plan'].get_view(
            self.env.ref('cs_piai.cs_piai_family_plan_view_form').id
        )['arch']
        self.assertIn('name="social_education_plan"', arch)
        self.assertIn('name="social_work_plan"', arch)

    def test_social_group_can_edit_both_areas(self):
        piai = self._make_piai()
        user = self.env['res.users'].create({
            'name': 'Usuario compartido TS/ES',
            'login': 'ts_es_shared_test',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('cs_piai.group_cs_social').id,
            ])],
        })
        plan = self.env['cs.piai.family.plan'].with_user(user).create({
            'piai_id': piai.id,
            'social_education_plan': 'ES',
            'social_work_plan': 'TS',
        })
        plan.write({'social_education_plan': 'ES2', 'social_work_plan': 'TS2'})
        self.assertEqual(plan.social_work_plan, 'TS2')
