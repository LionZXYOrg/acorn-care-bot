"""December approval: dinner-only cutover, exact meals, and separate intake."""
import copy
import json
from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import care
import inline_ui
from configuration import Runtime, validate_care_config
from nutrition_plan import apply_nutrition_plan, validate_nutrition_plan, replacement_config
from service import Bot
from storage import Store, migrate_morning_only_bowls
from test_service import FakeClient

ROOT = Path(__file__).resolve().parents[1]
OLD = json.loads((ROOT / 'nutrition-plan-2026-11.json').read_text())
PLAN = json.loads((ROOT / 'nutrition-plan-2026-12.json').read_text())
# Keep the original approval tests independent of later deployment revisions.
CURRENT_HOME = json.loads((ROOT / 'deploy/standalone/config.json').read_text())
HOME = replacement_config(CURRENT_HOME, PLAN)
HOME['nutrition_plan'] = PLAN
NOW = care.instant('2026-12-06T00:19:30+00:00')
KINDS = ('wet', 'wet_new', 'dry', 'dry_new')
EXPECTED = [
    ('2026-12-06', '2026-12-06', [0, 0, 20], [0, 0, 8], [0, 0, 22], [0, 0, 0]),
    ('2026-12-07', '2026-12-07', [30, 30, 30], [13, 13, 12], [8, 8, 9], [0, 0, 0]),
    ('2026-12-08', '2026-12-08', [22, 21, 22], [18, 18, 18], [9, 9, 10], [0, 0, 0]),
    ('2026-12-09', '2026-12-09', [13, 13, 14], [23, 23, 24], [10, 10, 10], [0, 0, 0]),
    ('2026-12-10', '2026-12-11', [0, 0, 0], [28, 28, 29], [12, 12, 12], [0, 0, 0]),
    ('2026-12-12', '2026-12-13', [0, 0, 0], [28, 28, 29], [9, 9, 9], [3, 3, 4]),
    ('2026-12-14', '2026-12-16', [0, 0, 0], [28, 28, 29], [6, 5, 6], [6, 7, 7]),
    ('2026-12-17', '2026-12-18', [0, 0, 0], [28, 28, 29], [3, 3, 3], [10, 9, 10]),
    ('2026-12-19', None, [0, 0, 0], [28, 28, 29], [0, 0, 0], [13, 12, 13]),
]


def old_state():
    state = care.initial()
    apply_nutrition_plan(state, OLD, care.instant(OLD['approved_at']))
    state['config'].update(automatic_repeats=False, previous_feeding_reminders=False,
                           bowls_morning_only=True, water_morning_only=True,
                           mention='@palmette @LionZXY', food_transfer_policy='add_full')
    for kind in ('bowls', 'water'):
        migrate_morning_only_bowls(state, NOW, kind)
    return state


def installed():
    state = old_state()
    apply_nutrition_plan(state, PLAN, NOW)
    state['last_tick'] = NOW.isoformat()
    return state


class DecemberPlanTests(unittest.TestCase):
    def test_approval_identity_labels_and_safe_storage_without_reminders(self):
        self.assertEqual(PLAN['id'], 'nutrition-2026-12-06-r1')
        self.assertEqual(PLAN['approved_message'], 'telegram_-1004424243504_786')
        self.assertEqual(PLAN['approved_at'], NOW.isoformat())
        self.assertIn('telegram_-1004424243504_784', PLAN['approval_context'])
        self.assertIn('234 kcal/day', PLAN['approval_context'])
        self.assertEqual([PLAN['food_products'][k]['label'] for k in KINDS],
                         ['Мусс', 'Jelly', 'Гастро сухой', 'Kitten Dry'])
        self.assertEqual(PLAN['storage_safety'], {
            'label_storage_limit_hours': None, 'do_not_issue_expired_open_can_food': True,
            'require_safe_source_for_servings_after_label_limit': True, 'reminders_enabled': False})
        self.assertEqual(PLAN['reported_eaten'][0]['grams'], {'wet': 41, 'wet_new': 16, 'dry': 13})
        self.assertNotIn('care_slots', PLAN)
        self.assertEqual(HOME['nutrition_plan'], PLAN)
        self.assertEqual(OLD['id'], 'nutrition-2026-11-09-r5')
        self.assertEqual(OLD['stages'][-1]['start'], '2026-12-12')

    def test_every_portion_on_every_date_through_and_after_transition(self):
        state = installed()
        validate_care_config(state['config'])
        self.assertEqual([(s['start'], s['end']) for s in PLAN['stages']],
                         [row[:2] for row in EXPECTED])
        day = NOW.date()
        while day <= date(2026, 12, 25):
            expected = [row for row in EXPECTED if row[0] <= day.isoformat()][-1]
            stage = care.stage_for(state, day)
            self.assertEqual(stage['start'], expected[0])
            for kind, weights in zip(KINDS, expected[2:]):
                self.assertEqual(stage[kind], weights, (day, kind))
                self.assertEqual(stage['daily_' + kind], sum(weights))
            for index, slot in enumerate(care.slots_for_day(state, day)):
                self.assertEqual(slot['time'], ['07:00', '14:00', '19:00'][index])
                cid = care.ensure_checklist(state, day, slot, index)
                tasks = {state['tasks'][key]['type']: state['tasks'][key]
                         for key in state['checklists'][cid]['task_ids']}
                for kind, weights in zip(KINDS, expected[2:]):
                    if weights[index]:
                        self.assertEqual(tasks[kind]['grams'], weights[index], (day, index, kind))
                        self.assertEqual(tasks[kind]['status'], 'pending')
                    else:
                        self.assertNotIn(kind, tasks, (day, index, kind))
                self.assertEqual(set(tasks) & set(care.CLEANING),
                                 [{'litter', 'bowls', 'water'}, set(), {'litter'}][index])
            day += timedelta(days=1)

    def test_cutover_sends_care_only_at_breakfast_no_lunch_and_exact_dinner_once(self):
        state = installed()
        morning = care.tick(state, care.instant('2026-12-06T07:00:00+00:00'))
        self.assertNotIn('Кормление', morning)
        self.assertNotIn('Сегодня новые порции', morning)
        self.assertIn('Почистить лоток', morning)
        self.assertEqual(care.tick(state, care.instant('2026-12-06T14:00:00+00:00')), 'NO_REPLY')
        self.assertNotIn('2026-12-06_14:00', state['checklists'])
        dinner = care.tick(state, care.instant('2026-12-06T19:00:00+00:00'))
        for text in ('☐ 20 г Мусс.', '☐ 8 г Jelly.', '☐ 22 г Гастро сухой.'):
            self.assertIn(text, dinner)
        for text in ('41 г', '16 г', '13 г', 'Kitten Dry', 'уточнить', 'хран', 'банки'):
            self.assertNotIn(text, dinner)
        self.assertEqual(care.tick(state, care.instant('2026-12-06T19:01:00+00:00')), 'NO_REPLY')
        notice = care.tick(state, care.instant('2026-12-06T19:30:00+00:00'))
        self.assertIn('Завтра в 07:00', notice)
        self.assertEqual(care.tick(state, care.instant('2026-12-06T20:00:00+00:00')), 'NO_REPLY')
        self.assertTrue(all(t['status'] == 'pending' for t in state['tasks'].values()))
        self.assertEqual(len(state['eaten_reports']), 1)

    def test_all_eight_notices_at_1930_once_tomorrow_breakfast_only(self):
        days = ['2026-12-06', '2026-12-07', '2026-12-08', '2026-12-09',
                '2026-12-11', '2026-12-13', '2026-12-16', '2026-12-18']
        self.assertFalse(PLAN['stages'][0]['morning_notice'])
        self.assertNotIn('advance_notice', PLAN['stages'][0])
        for stage, day in zip(PLAN['stages'][1:], days):
            with self.subTest(day=day):
                self.assertEqual(date.fromisoformat(stage['start']) - timedelta(days=1), date.fromisoformat(day))
                state = installed()
                state['last_tick'] = day + 'T19:00:00+00:00'
                care.tick(state, care.instant(day + 'T19:00:00+00:00'))
                self.assertEqual(care.tick(state, care.instant(day + 'T19:29:00+00:00')), 'NO_REPLY')
                text = care.tick(state, care.instant(day + 'T19:30:00+00:00'))
                self.assertIn('@palmette @LionZXY', text)
                self.assertIn(stage['advance_notice'], text)
                self.assertIn('Завтра в 07:00', text)
                for kind in KINDS:
                    if stage[kind][0]:
                        self.assertIn(f'{stage[kind][0]} г {PLAN["food_products"][kind]["label"]}', text)
                for forbidden in ('14:00', '19:00', 'суточ', 'сутки', 'хран', 'банки', '☐'):
                    self.assertNotIn(forbidden, text)
                self.assertLess(len(text), 300)
                self.assertEqual(care.tick(state, care.instant(day + 'T19:31:00+00:00')), 'NO_REPLY')
                self.assertEqual(care.tick(state, care.instant(day + 'T22:00:00+00:00')), 'NO_REPLY')

    def test_first_morning_notices_show_current_meal_only(self):
        for stage in PLAN['stages'][1:]:
            state = installed()
            state['last_tick'] = stage['start'] + 'T06:59:00+00:00'
            text = care.tick(state, care.instant(stage['start'] + 'T07:00:00+00:00'))
            self.assertIn('Сегодня новые порции!', text)
            for kind in KINDS:
                if stage[kind][0]:
                    self.assertIn(f'☐ {stage[kind][0]} г {PLAN["food_products"][kind]["label"]}.', text)
            for forbidden in ('14:00', '19:00', 'суточ', 'хран', 'банки'):
                self.assertNotIn(forbidden, text)
            refreshed = care.refresh(state, state['last_emission_id'],
                                     care.instant(stage['start'] + 'T07:01:00+00:00'))
            self.assertNotIn('Сегодня новые порции!', refreshed)

    def test_no_backfilled_notice_or_superseded_queued_notice(self):
        state = installed()
        care.tick(state, care.instant('2026-12-07T07:00:00+00:00'))
        self.assertNotIn('dec_2026_12_07', state.get('nutrition_notices', {}))
        stale = {'at': NOW.isoformat(), 'notices': ['old daily totals'],
                 'nutrition_notices': {'dry_step_1': 'old daily totals'}}
        self.assertEqual(care.emission_notices(state, stale, NOW), [])

    def test_plan_preserves_snapshots_carryovers_treatment_and_audit_on_restart(self):
        root = ROOT / '.test-tmp'
        root.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as directory:
            store = Store(Path(directory) / 'state.json')
            with patch.object(care, 'BOOT_CONFIG', {**care.BOOT_CONFIG, 'nutrition_plan': OLD}):
                store.bind(12345, -1000000000001, 42, NOW, fresh_start=True)
            with store.transaction() as state:
                cid = care.ensure_checklist(state, date(2026, 12, 5), state['config']['slots'][0], 0)
                state['tasks'][cid + '_wet'].update(status='done', done_by='owner', done_at=NOW.isoformat())
                state['carryovers'] = {'saved': {'source_ids': ['source'], 'food_grams': {'source': 7}}}
                state['inline_receipts'] = {'saved': {'saved': True}}
                state['config']['treatments'] = copy.deepcopy(HOME['treatments'])
            before = store.snapshot()
            with patch.object(care, 'BOOT_CONFIG', HOME):
                store.bind(12345, -1000000000001, 42, NOW)
                after = store.snapshot()
                store.bind(12345, -1000000000001, 42, NOW)
            again = store.snapshot()
            for key in ('tasks', 'checklists', 'carryovers', 'inline_receipts', 'standalone'):
                self.assertEqual(after[key], before[key], key)
                self.assertEqual(again[key], after[key], key)
            self.assertEqual(after['config']['treatments'], before['config']['treatments'])
            self.assertEqual(after['config']['food_transfer_policy'], 'planned_only')
            self.assertIn(OLD['id'], after['applied_nutrition_plans'])
            self.assertIn(PLAN['id'], after['applied_nutrition_plans'])
            self.assertEqual(again['eaten_reports'], after['eaten_reports'])
            self.assertEqual(again['revision'], after['revision'])
            self.assertEqual(again['nutrition_plan_history'], after['nutrition_plan_history'])

    def test_new_food_transfers_never_add_grams_but_cleaning_still_moves(self):
        state = installed()
        day = date(2026, 12, 7)
        cid = care.ensure_checklist(state, day, state['config']['slots'][0], 0)
        now = care.wall(day, '07:01')
        result = care.move_to_next(state, cid + '_wet', 'owner', now)
        self.assertNotIn('food_added_grams', result)
        self.assertNotIn('food_grams', state['carryovers'][result['target_id']])
        clean = care.move_to_next(state, cid + '_bowls', 'owner', now)
        lunch = care.ensure_checklist(state, day, state['config']['slots'][1], 1)
        self.assertEqual(state['tasks'][lunch + '_wet']['grams'], 30)
        self.assertNotIn('carried_grams', state['tasks'][lunch + '_wet'])
        self.assertEqual(state['tasks'][clean['target_id']]['type'], 'bowls')
        self.assertEqual(state['tasks'][clean['target_id']]['carried_from'], [cid + '_bowls'])
        self.assertFalse(state['config']['slots'][1]['cleaning'])

    def test_explicit_existing_food_carry_is_not_discarded_or_reinterpreted(self):
        state = old_state()
        day = date(2026, 12, 5)
        cid = care.ensure_checklist(state, day, state['config']['slots'][2], 2)
        result = care.move_to_next(state, cid + '_dry', 'owner', care.wall(day, '19:01'))
        queue = copy.deepcopy(state['carryovers'])
        apply_nutrition_plan(state, PLAN, NOW)
        self.assertEqual(state['carryovers'], queue)
        breakfast = care.ensure_checklist(state, NOW.date(), state['config']['slots'][0], 0)
        carried = state['tasks'][breakfast + '_dry']
        self.assertEqual(carried['grams'], result['food_added_grams'])
        self.assertEqual(carried['planned_grams'], 0)
        self.assertEqual(carried['status'], 'pending')
        care.ensure_checklist(state, NOW.date(), state['config']['slots'][0], 0)
        self.assertEqual(carried['grams'], result['food_added_grams'])

    def test_hold_is_preserved_and_suppresses_notices_not_care(self):
        state = old_state()
        care.health_hold(state, 'owner', 'Synthetic review', NOW)
        held = copy.deepcopy(care.stage_for(state, NOW.date()))
        apply_nutrition_plan(state, PLAN, NOW)
        self.assertEqual(care.stage_for(state, date(2026, 12, 19)), held)
        state['last_tick'] = NOW.isoformat()
        care.tick(state, care.instant('2026-12-06T19:00:00+00:00'))
        self.assertEqual(care.tick(state, care.instant('2026-12-06T19:30:00+00:00')), 'NO_REPLY')
        self.assertTrue(state['tasks'])

    def test_identity_is_immutable_and_invalid_options_make_no_changes(self):
        state = installed()
        before = copy.deepcopy(state)
        changed = copy.deepcopy(PLAN)
        changed['stages'][0]['dry'][2] = 23
        with self.assertRaises(ValueError):
            apply_nutrition_plan(state, changed, NOW)
        self.assertEqual(state, before)
        for key, value in [('food_transfer_policy', 'anything'), ('notice_scope', 'all_meals'),
                           ('food_display', 'unsafe'), ('reported_eaten', {}),
                           ('storage_safety', {'reminders_enabled': True})]:
            changed = copy.deepcopy(PLAN)
            changed[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_nutrition_plan(changed, state['config'])
        self.assertEqual(state, before)


class DecemberServiceTests(unittest.TestCase):
    def test_single_worker_dinner_delivery_buttons_and_restart(self):
        with tempfile.TemporaryDirectory(dir=ROOT / '.test-tmp') as directory:
            path = Path(directory) / 'state.json'
            store = Store(path)
            runtime = Runtime(-1000000000001, 42, frozenset({101}), path)
            client = FakeClient()
            now = NOW
            bot = Bot(runtime, client, 12345, 'example_care_bot', store, lambda: now)
            with patch.object(care, 'BOOT_CONFIG', HOME):
                store.bind(12345, runtime.chat_id, runtime.topic_id, now, fresh_start=True)
                now = care.instant('2026-12-06T07:00:00+00:00')
                bot.dispatch_once()
                sends = [p for method, p in client.calls if method == 'sendMessage']
                self.assertEqual(len(sends), 1)
                self.assertNotIn('Кормление', sends[0]['text'])
                now = care.instant('2026-12-06T14:00:00+00:00')
                bot.dispatch_once()
                self.assertEqual(len([p for m, p in client.calls if m == 'sendMessage']), 1)
                now = care.instant('2026-12-06T19:00:00+00:00')
                bot.dispatch_once()
                sends = [p for method, p in client.calls if method == 'sendMessage']
                self.assertEqual(len(sends), 2)
                self.assertIn('20 г Мусс', sends[-1]['text'])
                self.assertIn('8 г Jelly', sends[-1]['text'])
                self.assertIn('22 г Гастро сухой', sends[-1]['text'])
                buttons = sends[-1]['reply_markup']['inline_keyboard']
                self.assertEqual(len(buttons), 4)  # Three products and litter care.
                self.assertTrue(all(len(row) == 2 for row in buttons))
                self.assertTrue(all('К следующему уходу' in row[1]['text'] for row in buttons))
                before = store.snapshot()
                self.assertTrue(all(t['status'] == 'pending' for t in before['tasks'].values()))
                store.bind(12345, runtime.chat_id, runtime.topic_id, now)
                bot.dispatch_once()
                self.assertEqual(store.snapshot()['tasks'], before['tasks'])
                self.assertEqual(len([p for m, p in client.calls if m == 'sendMessage']), 2)
                panel = next(p for p in store.snapshot()['inline_panels'].values()
                             if p.get('primary') == '2026-12-06_19:00')
                reports = copy.deepcopy(store.snapshot()['eaten_reports'])
                callback = {'update_id': 100, 'callback_query': {
                    'id': 'december-complete', 'data': inline_ui.PREFIX + panel['nonce'] + ':0',
                    'from': {'id': 101, 'is_bot': False},
                    'message': {'message_id': panel['pages'][-1]['message_id'],
                                'chat': {'id': runtime.chat_id}, 'message_thread_id': runtime.topic_id,
                                'from': {'id': 12345, 'is_bot': True}}}}
                bot.process_update(callback)
                saved = store.snapshot()
                self.assertEqual(saved['tasks'][panel['task_ids'][0]]['status'], 'done')
                self.assertEqual(saved['eaten_reports'], reports)
                bot.process_update(callback)
                self.assertEqual(store.snapshot()['tasks'], saved['tasks'])


class EatenCommandTests(unittest.TestCase):
    def setUp(self):
        self.state = installed()
        self.now = care.instant('2026-12-06T19:01:00+00:00')
        self.cid = care.ensure_checklist(self.state, NOW.date(), self.state['config']['slots'][2], 2)
        self.key = self.cid + '_wet'
        self.bot = Bot(Runtime(-1000000000001, 42, frozenset({101}), ROOT / '.test-tmp/unused'),
                       FakeClient(), 12345, 'example_care_bot')

    def message(self, text, mid=900):
        return {'message_id': mid, 'chat': {'id': -1000000000001}, 'message_thread_id': 42,
                'from': {'id': 101, 'is_bot': False}, 'text': text}

    def test_eaten_is_separate_and_duplicate_delivery_does_not_add_intake(self):
        before = copy.deepcopy(self.state['tasks'])
        answer = self.bot.message(self.state, self.message('/eaten ' + self.key + ' 12.5'), self.now)
        self.assertIn('12.5 г', answer)
        self.assertEqual(self.state['tasks'], before)
        self.assertEqual(self.state['eaten_reports']['telegram_message_900']['grams'], {'wet': 12.5})
        self.assertEqual(self.state['eaten_reports']['telegram_message_900']['reported_by'], 'telegram:101')
        self.bot.message(self.state, self.message('/eaten ' + self.key + ' 12.5'), self.now)
        self.assertEqual(len(self.state['eaten_reports']), 2)  # Includes the approved daily intake.
        self.assertNotIn('carryovers', self.state)
        self.bot.message(self.state, self.message('/done ' + self.key, 901), self.now)
        self.assertEqual(self.state['tasks'][self.key]['status'], 'done')
        self.assertEqual(self.state['eaten_reports']['telegram_message_900']['grams'], {'wet': 12.5})

    def test_completion_alone_never_records_eaten(self):
        reports = copy.deepcopy(self.state['eaten_reports'])
        self.bot.message(self.state, self.message('/done ' + self.key), self.now)
        self.assertEqual(self.state['eaten_reports'], reports)

    def test_invalid_future_cleaning_nonfinite_or_unauthorized_reports_do_not_change_tasks(self):
        future = care.ensure_checklist(self.state, date(2026, 12, 7), self.state['config']['slots'][0], 0)
        before = copy.deepcopy(self.state)
        for text in ('/eaten ' + self.key + ' -1', '/eaten ' + self.key + ' nan',
                     '/eaten ' + self.key + ' inf', '/eaten ' + future + '_wet 1',
                     '/eaten ' + self.cid + '_litter 1', '/eaten missing 1'):
            self.bot.message(self.state, self.message(text), self.now)
            self.assertEqual(self.state, before)
        message = self.message('/eaten ' + self.key + ' 1')
        message['from']['id'] = 999
        self.assertIsNone(self.bot.message(self.state, message, self.now))
        self.assertEqual(self.state, before)


if __name__ == '__main__':
    unittest.main()
