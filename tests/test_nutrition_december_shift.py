"""Move approved future stages one day earlier without changing care history."""
import copy
import json
from datetime import date, timedelta
from pathlib import Path
import unittest

import care
from nutrition_plan import apply_nutrition_plan, validate_nutrition_plan
from test_nutrition_december import installed, KINDS, PLAN as ORIGINAL

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / 'nutrition-plan-2026-12-r2.json').read_text())
HOME = json.loads((ROOT / 'deploy/standalone/config.json').read_text())
NOW = care.instant('2026-12-06T10:50:49+00:00')


class ShiftDecemberTests(unittest.TestCase):
    def state(self):
        state = installed()
        care.tick(state, care.instant('2026-12-06T07:00:00+00:00'))
        state['last_tick'] = NOW.isoformat()
        return state

    def test_explicit_approval_and_both_home_profiles(self):
        validate_nutrition_plan(PLAN, HOME)
        self.assertEqual(HOME['nutrition_plan'], PLAN)
        self.assertEqual(PLAN['approved_message'], 'telegram_-1004424243504_793')
        self.assertEqual(PLAN['approved_at'], NOW.isoformat())
        self.assertNotEqual(PLAN['id'], ORIGINAL['id'])
        self.assertEqual(PLAN['effective'], '2026-12-06')
        self.assertEqual(PLAN['reported_eaten'], ORIGINAL['reported_eaten'])
        self.assertEqual(PLAN['storage_safety'], ORIGINAL['storage_safety'])
        self.assertEqual([s['time'] for s in HOME['slots']], ['07:00', '14:00', '19:00'])

    def test_dates_shift_but_products_grams_and_stage_lengths_do_not(self):
        self.assertEqual(len(PLAN['stages']), len(ORIGINAL['stages']) - 1)
        for old, new in zip(ORIGINAL['stages'][1:], PLAN['stages']):
            for key in ('start', 'end'):
                expected = ((date.fromisoformat(old[key]) - timedelta(days=1)).isoformat()
                            if old[key] else None)
                self.assertEqual(new[key], expected)
            for key in (*KINDS, *('daily_' + kind for kind in KINDS),
                        'advance_notice', 'morning_notice', 'label'):
                self.assertEqual(new[key], old[key])
        self.assertEqual(PLAN['stages'][-1]['start'], '2026-12-18')

    def test_saved_breakfast_history_intake_care_and_transfers_survive(self):
        state = self.state()
        cid = care.ensure_checklist(state, NOW.date(), state['config']['slots'][0], 0)
        state['tasks'][cid + '_water'].update(status='done', done_by='owner', done_at=NOW.isoformat())
        state['config']['treatments'] = copy.deepcopy(HOME['treatments'])
        state['carryovers'] = {'saved': {'checklist': '2026-12-20_14:00', 'source_ids': ['source'], 'food_grams': {'source': 7}}}
        before = copy.deepcopy(state)
        self.assertTrue(apply_nutrition_plan(state, PLAN, NOW))
        for key in ('tasks', 'checklists', 'carryovers', 'eaten_reports'):
            self.assertEqual(state[key], before[key])
        self.assertEqual(state['config']['slots'], before['config']['slots'])
        self.assertEqual(state['config'].get('treatments'), before['config'].get('treatments'))
        self.assertFalse(apply_nutrition_plan(state, PLAN, NOW))
        self.assertIn(ORIGINAL['id'], state['applied_nutrition_plans'])
        for day, slot, grams in [('2026-12-06', 1, (30, 13, 8, 0)),
                                 ('2026-12-06', 2, (30, 12, 9, 0)),
                                 ('2026-12-07', 0, (22, 18, 9, 0))]:
            target = care.ensure_checklist(state, date.fromisoformat(day), state['config']['slots'][slot], slot)
            for kind, amount in zip(KINDS, grams):
                self.assertEqual(state['tasks'].get(target + '_' + kind, {}).get('grams', 0), amount)

    def test_no_earlier_meal_backfill_or_old_remainder_in_new_dispatch(self):
        state = self.state()
        care.tick(state, care.instant('2026-12-06T07:00:00+00:00'))
        before = copy.deepcopy(state['checklists'])
        apply_nutrition_plan(state, PLAN, NOW)
        self.assertEqual(care.tick(state, NOW), 'NO_REPLY')
        self.assertEqual(state['checklists'], before)
        lunch = care.tick(state, care.instant('2026-12-06T14:00:00+00:00'))
        for text in ('30 г Мусс', '13 г Jelly', '8 г Гастро сухой'):
            self.assertIn(text, lunch)
        dinner = care.tick(state, care.instant('2026-12-06T19:00:00+00:00'))
        for text in ('30 г Мусс', '12 г Jelly', '9 г Гастро сухой'):
            self.assertIn(text, dinner)
        self.assertNotIn('22 г Гастро сухой', dinner)
        self.assertEqual(care.tick(state, care.instant('2026-12-06T19:01:00+00:00')), 'NO_REPLY')

    def test_seven_shifted_notices_once_at_1930_and_no_backfill(self):
        days = ['2026-12-06', '2026-12-07', '2026-12-08', '2026-12-10',
                '2026-12-12', '2026-12-15', '2026-12-17']
        state = self.state()
        apply_nutrition_plan(state, PLAN, NOW)
        self.assertEqual(care.tick(state, NOW), 'NO_REPLY')
        self.assertNotIn(PLAN['stages'][0]['id'], state.get('nutrition_notices', {}))
        for day, stage in zip(days, PLAN['stages'][1:]):
            with self.subTest(day=day):
                state = self.state()
                apply_nutrition_plan(state, PLAN, NOW)
                state['last_tick'] = day + 'T19:00:00+00:00'
                care.tick(state, care.instant(state['last_tick']))
                text = care.tick(state, care.instant(day + 'T19:30:00+00:00'))
                self.assertIn('Завтра в 07:00', text)
                self.assertIn(stage['advance_notice'], text)
                self.assertNotIn('14:00', text)
                self.assertNotIn('19:00', text)
                self.assertEqual(care.tick(state, care.instant(day + 'T19:31:00+00:00')), 'NO_REPLY')

    def test_health_hold_is_not_released(self):
        state = self.state()
        care.health_hold(state, 'owner', 'Synthetic hold', NOW)
        held = copy.deepcopy(care.stage_for(state, NOW.date()))
        apply_nutrition_plan(state, PLAN, NOW)
        self.assertEqual(care.stage_for(state, date(2026, 12, 18)), held)
        self.assertTrue(state['progression_hold'])


if __name__ == '__main__':
    unittest.main()
