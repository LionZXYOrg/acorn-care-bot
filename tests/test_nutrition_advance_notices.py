"""Meal-only nutrition notices use generated care and temporary state files."""
import copy
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import care
import treatments
import yaml
from configuration import Runtime, load_care_config, validate_care_config
from nutrition_plan import apply_nutrition_plan
from service import Bot
from storage import Store
from test_service import BOT_ID, CHAT, TOPIC, FakeClient
from test_treatments import DEFINITION

ROOT = Path(__file__).resolve().parents[1]
HOME = json.loads((ROOT / 'deploy/standalone/config.json').read_text())
PLAN = json.loads((ROOT / 'nutrition-plan-2026-12-r2.json').read_text())
OMITTED = object()


def at(day='2026-12-06', hhmm='19:30'):
    return care.wall(date.fromisoformat(day), hhmm)


def installed(flag=False):
    with patch.object(care, 'BOOT_CONFIG', HOME):
        state = care.initial()
    apply_nutrition_plan(state, PLAN, at(hhmm='06:59'))
    if flag is OMITTED:
        state['config'].pop('nutrition_advance_notices', None)
    else:
        state['config']['nutrition_advance_notices'] = flag
    state['last_tick'] = care.iso(at(hhmm='06:59'))
    return state


class AdvanceNoticeTests(unittest.TestCase):
    def test_flag_is_optional_and_strictly_boolean(self):
        config = installed(OMITTED)['config']
        validate_care_config(config)
        for value in (True, False):
            validate_care_config({**config, 'nutrition_advance_notices': value})
        for value in (None, 0, 1, 0.0, 1.0, 'false', 'true', [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'advance nutrition notice flag'):
                validate_care_config({**config, 'nutrition_advance_notices': value})

    def test_active_and_suspended_home_profiles_disable_only_advance_notices(self):
        chart = yaml.safe_load((ROOT / 'charts/telegram-bot-suite/values-home.yaml').read_text())
        worker = next(worker for worker in chart['workers'] if worker['id'] == 'acorn')
        embedded = json.loads(worker['config']['config.json'])
        self.assertEqual(embedded, HOME)
        self.assertIs(HOME['nutrition_advance_notices'], False)
        self.assertEqual(HOME['nutrition_plan'], PLAN)
        self.assertEqual(HOME['nutrition_plan_id'], 'nutrition-2026-12-06-r2')
        self.assertEqual([slot['time'] for slot in HOME['slots']], ['07:00', '14:00', '19:00'])
        self.assertEqual(chart['replicas'], 0)
        suite = yaml.safe_load((ROOT / 'deploy/suite/helmrelease.yaml').read_text())
        standalone = yaml.safe_load((ROOT / 'deploy/standalone/deployment.yaml').read_text())
        self.assertIs(suite['spec']['suspend'], True)
        self.assertEqual(standalone['spec']['replicas'], 1)
        # The legacy example has no advance notices, so it keeps the optional default.
        example = load_care_config(ROOT / 'config.example.json')
        self.assertFalse(any(stage.get('advance_notice') for stage in example['stages']))
        self.assertNotIn('nutrition_advance_notices', example)

    def test_every_shifted_1930_notice_and_later_fallback_are_disabled(self):
        for stage in PLAN['stages'][1:]:
            day = (date.fromisoformat(stage['start']) - timedelta(days=1)).isoformat()
            with self.subTest(day=day):
                state = installed()
                state['last_tick'] = care.iso(at(day, '18:59'))
                self.assertNotEqual(care.tick(state, at(day, '19:00')), 'NO_REPLY')
                for hhmm in ('19:30', '19:31', '20:00', '22:59'):
                    self.assertEqual(care.tick(state, at(day, hhmm)), 'NO_REPLY')
                self.assertEqual(state.get('nutrition_notices', {}), {})
                self.assertTrue(all(not item['nutrition_notices'] for item in state['emissions'].values()))
                morning = care.tick(state, at(stage['start'], '07:00'))
                self.assertIn('Сегодня новые порции!', morning)
                self.assertNotIn(stage['advance_notice'], morning)
                self.assertNotIn('Завтра в', morning)
                self.assertEqual(state.get('nutrition_notices', {}), {})

    def test_default_and_explicit_true_preserve_notices_and_deduplication(self):
        for stage in PLAN['stages'][1:]:
            day = (date.fromisoformat(stage['start']) - timedelta(days=1)).isoformat()
            omitted, enabled = installed(OMITTED), installed(True)
            for state in (omitted, enabled):
                state['last_tick'] = care.iso(at(day, '18:59'))
                care.tick(state, at(day, '19:00'))
            left = care.tick(omitted, at(day))
            right = care.tick(enabled, at(day))
            with self.subTest(day=day):
                self.assertEqual(left, right)
                self.assertIn(stage['advance_notice'], left)
                self.assertIn('Завтра в 07:00', left)
                for state in (omitted, enabled):
                    self.assertIn(stage['id'], state['nutrition_notices'])
                    self.assertIn(stage['advance_notice'], care.refresh(state, state['last_emission_id'], at(day)))
                    self.assertEqual(care.tick(state, at(day, '19:31')), 'NO_REPLY')

    def test_07_14_19_checklists_portions_and_morning_banner_are_identical(self):
        for stage in PLAN['stages']:
            disabled, enabled = installed(False), installed(True)
            for state in (disabled, enabled):
                state['last_tick'] = care.iso(at(stage['start'], '06:59'))
            for hhmm in ('07:00', '14:00', '19:00'):
                now = at(stage['start'], hhmm)
                left, right = care.tick(disabled, now), care.tick(enabled, now)
                with self.subTest(day=stage['start'], hhmm=hhmm):
                    self.assertEqual(left, right)
                    self.assertNotEqual(left, 'NO_REPLY')
                    if hhmm == '07:00' and stage.get('morning_notice'):
                        self.assertIn('Сегодня новые порции!', left)
                    self.assertEqual(disabled['tasks'], enabled['tasks'])
                    self.assertEqual(disabled['checklists'], enabled['checklists'])
                    for index, slot in enumerate(disabled['config']['slots']):
                        cid = stage['start'] + '_' + slot['time']
                        if cid not in disabled['checklists']:
                            continue
                        for kind in care.FOOD_TYPES:
                            self.assertEqual(disabled['tasks'].get(cid + '_' + kind, {}).get('grams', 0),
                                             stage[kind][index])

    def test_render_filters_only_tagged_advance_notices(self):
        state = installed(True)
        care.tick(state, at(hhmm='19:00'))
        care.tick(state, at())
        eid = state['last_emission_id']
        item = state['emissions'][eid]
        item['notices'].extend(['An unrelated notice', 'A veterinary notice'])
        item['vet_notice'] = 'A veterinary notice'
        before = copy.deepcopy(state)
        state['config']['nutrition_advance_notices'] = False
        self.assertEqual(care.emission_notices(state, item, at()),
                         ['An unrelated notice', 'A veterinary notice'])
        text = care.refresh(state, eid, at())
        self.assertIn('An unrelated notice', text)
        self.assertIn('A veterinary notice', text)
        self.assertNotIn('Завтра в', text)
        self.assertEqual(state['emissions'], before['emissions'])
        self.assertEqual(state['nutrition_notices'], before['nutrition_notices'])
        self.assertEqual(state['tasks'], before['tasks'])

    def test_health_hold_still_freezes_stages_and_keeps_scheduled_care(self):
        state = installed(False)
        care.health_hold(state, 'owner', 'Synthetic health review', at(hhmm='06:59'))
        hold = copy.deepcopy(state['progression_hold'])
        held_stage = copy.deepcopy(care.stage_for(state, at().date()))
        for day in ('2026-12-06', '2026-12-07'):
            for hhmm in ('07:00', '14:00', '19:00'):
                self.assertNotEqual(care.tick(state, at(day, hhmm)), 'NO_REPLY')
            self.assertEqual(care.tick(state, at(day)), 'NO_REPLY')
            self.assertEqual(care.stage_for(state, at(day).date()), held_stage)
        self.assertEqual(state['progression_hold'], hold)


class AdvanceNoticePersistenceTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(directory) / 'state.json'
        self.store = Store(self.path)
        with patch.object(care, 'BOOT_CONFIG', {**HOME, 'nutrition_advance_notices': True}):
            self.store.bind(BOT_ID, CHAT, TOPIC, at(hhmm='18:59'), fresh_start=True)
        self.client = FakeClient()
        self.bot = Bot(Runtime(CHAT, TOPIC, frozenset({101}), self.path), self.client,
                       BOT_ID, 'example_care_bot', self.store)
        with self.store.transaction() as state:
            care.tick(state, at(hhmm='19:00'))

    def prepare(self, mixed=False):
        with self.store.transaction() as state:
            text = care.tick(state, at())
            self.assertIn('Завтра в 07:00', text)
            eid = state['last_emission_id']
            if mixed:
                item = state['emissions'][eid]
                item['primary'] = '2026-12-06_19:00'
                item['notices'].append('An unrelated notice')
                text = care.refresh(state, eid, at())
            panel = self.bot.prepare_reminder(state, eid, text, at())
            key = 'reminder:' + eid
            state['standalone']['outbox'][key] = {
                'status': 'pending', 'panel': panel['nonce'], 'emission': eid,
                'message_ids': [], 'retry_at': 0}
        return key

    def reload(self, flag=False):
        with patch.object(care, 'BOOT_CONFIG', {'nutrition_advance_notices': flag}):
            self.store = Store(self.path)
            self.store.bind(BOT_ID, CHAT, TOPIC, at())
        self.bot.store = self.store

    def test_worker_has_no_evening_notice_and_keeps_next_morning_checklist(self):
        self.reload()
        now = at()
        self.bot.clock = lambda: now
        self.bot.dispatch_once()
        now = at(hhmm='22:00')
        self.bot.dispatch_once()
        self.assertFalse(any(method == 'sendMessage' for method, _ in self.client.calls))
        self.assertEqual(self.store.snapshot().get('nutrition_notices', {}), {})
        now = at('2026-12-07', '07:00')
        self.bot.dispatch_once()
        sends = [payload for method, payload in self.client.calls if method == 'sendMessage']
        self.assertEqual(len(sends), 1)
        self.assertIn('Сегодня новые порции!', sends[0]['text'])
        self.assertIn('22 г Мусс', sends[0]['text'])
        self.assertNotIn('Завтра в', sends[0]['text'])
        self.assertTrue(sends[0]['reply_markup']['inline_keyboard'])

    def test_saved_pending_notice_is_suppressed_on_delivery_after_restart(self):
        key = self.prepare()
        before = self.store.snapshot()
        self.reload()
        self.bot.deliver(key, at())
        saved = self.store.snapshot()
        self.assertFalse(any(method == 'sendMessage' for method, _ in self.client.calls))
        self.assertEqual(saved['standalone']['outbox'][key]['status'], 'suppressed')
        self.assertEqual(saved['emissions'], before['emissions'])
        self.assertEqual(saved['nutrition_notices'], before['nutrition_notices'])
        self.assertEqual(saved['tasks'], before['tasks'])

    def test_saved_pending_notice_has_no_later_or_morning_delivery(self):
        key = self.prepare()
        self.reload()
        for now in (at(hhmm='22:00'), at('2026-12-07', '07:00')):
            with self.store.transaction() as state:
                state['standalone']['outbox'][key]['status'] = 'pending'
            self.bot.deliver(key, now)
            self.assertEqual(self.store.snapshot()['standalone']['outbox'][key]['status'], 'suppressed')
        self.assertFalse(any(method == 'sendMessage' for method, _ in self.client.calls))

    def test_mixed_pending_delivery_keeps_meal_care_treatment_and_unrelated_notice(self):
        with self.store.transaction() as state:
            definition = {**DEFINITION, 'id': 'synthetic', 'start': '2026-12-06', 'slot': 'dinner'}
            treatments.apply_configuration(state, [*state['config']['treatments'], definition],
                                           at(hhmm='19:00'))
            self.assertIn('Credelio', care.tick(state, at(hhmm='19:00')))
        key = self.prepare(mixed=True)
        before = self.store.snapshot()
        self.reload()
        self.bot.deliver(key, at())
        text = '\n'.join(payload['text'] for method, payload in self.client.calls if method == 'sendMessage')
        self.assertIn('Ужин', text)
        self.assertIn('30 г Мусс', text)
        self.assertIn('12 г Jelly', text)
        self.assertIn('9 г Гастро сухой', text)
        self.assertIn('Почистить лоток', text)
        self.assertIn('Credelio', text)
        self.assertIn('An unrelated notice', text)
        self.assertNotIn('Завтра в', text)
        saved = self.store.snapshot()
        self.assertEqual(saved['standalone']['outbox'][key]['status'], 'sent')
        self.assertEqual(saved['tasks'], before['tasks'])
        panel = saved['inline_panels'][saved['standalone']['outbox'][key]['panel']]
        self.assertIn('2026-12-06_19:00_treatment_synthetic', panel['task_ids'])

    def test_partial_delivery_is_not_rebound_or_replayed(self):
        key = self.prepare()
        with self.store.transaction() as state:
            job = state['standalone']['outbox'][key]
            job['message_ids'] = [701]
            panel = state['inline_panels'][job['panel']]
            panel['pages'][0]['message_id'] = 701
        before = self.store.snapshot()
        self.reload()
        self.bot.deliver(key, at())
        saved = self.store.snapshot()
        self.assertFalse(any(method == 'sendMessage' for method, _ in self.client.calls))
        self.assertEqual(saved['standalone']['outbox'][key]['status'], 'needs_review')
        self.assertEqual(saved['standalone']['outbox'][key]['message_ids'], [701])
        self.assertEqual(saved['standalone']['outbox'][key]['panel'],
                         before['standalone']['outbox'][key]['panel'])

    def test_reload_preserves_confirmations_carryovers_holds_and_plan_records(self):
        self.prepare()
        with self.store.transaction() as state:
            cid = '2026-12-06_19:00'
            care.complete_button(state, care.button_text(state['tasks'][cid + '_wet']),
                                 'owner', 'synthetic-confirmation', at(hhmm='19:31'))
            care.move_to_next(state, cid + '_dry', 'owner', at(hhmm='19:31'))
            care.move_to_next(state, cid + '_litter', 'owner', at(hhmm='19:31'))
            care.health_hold(state, 'owner', 'Synthetic health review', at(hhmm='19:31'))
            state['reminder_pause'] = {'until': 'indefinite'}
        before = self.store.snapshot()
        self.reload()
        saved = self.store.snapshot()
        self.assertEqual(saved['config'], {**before['config'], 'nutrition_advance_notices': False})
        for key in set(before) - {'config', 'audit'}:
            self.assertEqual(saved[key], before[key], key)
        self.reload()
        changes = [item for item in self.store.snapshot()['audit']
                   if item['kind'] == 'nutrition_advance_notices_changed']
        self.assertEqual(len(changes), 1)
        # Omission preserves an existing explicit preference, rather than resetting it.
        with patch.object(care, 'BOOT_CONFIG', {}):
            self.store.bind(BOT_ID, CHAT, TOPIC, at())
        self.assertIs(self.store.snapshot()['config']['nutrition_advance_notices'], False)
        self.reload(True)
        self.assertIs(self.store.snapshot()['config']['nutrition_advance_notices'], True)
        self.assertEqual(self.store.snapshot()['tasks'], before['tasks'])
        self.assertEqual(self.store.snapshot()['carryovers'], before['carryovers'])

    def test_reload_applies_flag_after_nutrition_reconfiguration(self):
        def replace(state, plan, now):
            state['config']['nutrition_advance_notices'] = True
        with patch.object(care, 'BOOT_CONFIG', {'nutrition_advance_notices': False,
                                               'nutrition_plan': PLAN}), patch(
                'nutrition_plan.apply_nutrition_plan', side_effect=replace) as apply:
            self.store.bind(BOT_ID, CHAT, TOPIC, at())
        apply.assert_called_once()
        self.assertIs(self.store.snapshot()['config']['nutrition_advance_notices'], False)

    def test_enabled_saved_notice_still_delivers_once(self):
        key = self.prepare()
        self.reload(True)
        self.bot.deliver(key, at())
        self.bot.deliver(key, at())
        sends = [payload for method, payload in self.client.calls if method == 'sendMessage']
        self.assertEqual(len(sends), 1)
        self.assertIn('Завтра в 07:00', sends[0]['text'])
        self.assertEqual(self.store.snapshot()['standalone']['outbox'][key]['status'], 'sent')


if __name__ == '__main__':
    unittest.main()
