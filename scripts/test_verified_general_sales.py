import json
import unittest
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from bs4 import BeautifulSoup
from performance_entities import build_public_events
from verified_general_sales import apply_verified_general_sales, REGISTRY
from promoter_general_sale_guard import parse_known_performance, extract_general_sale, merge
from fix_missing_application_start_ui import _patch_static_ticket_option

class GeneralSalesTest(unittest.TestCase):
    def setUp(self):
        self.observations = json.loads(REGISTRY.read_text())['observations']
        self.raw = [dict(id=r['id']+'-show',group=r['group'],eventDate=r['eventDate'],startTime=r['startTime'],title=r['titleContains'],eventScope='kawaii-lab',ticketType='現在受付なし',venue='東京都 Zepp Shinjuku(TOKYO)' if r['group']=='SWEET STEADY' else '東京都 有明アリーナ') for r in self.observations if r.get('eventScope') != 'external']

    def test_verified_offers_preserve_performance_count_and_survive_rebuild(self):
        public, _ = build_public_events(self.raw)
        before = len(public)
        apply_verified_general_sales(public, self.observations)
        self.assertEqual(len(public), before)
        once = deepcopy(public)
        apply_verified_general_sales(public, self.observations)
        self.assertEqual(once, public)
        for row in self.observations:
            if row.get('eventScope') == 'external':
                continue
            matches = [e for e in public if e.get('group') == row['group'] and e.get('eventDate') == row['eventDate'] and e.get('startTime') == row['startTime']]
            self.assertEqual(len(matches), 1)
            offer = next(o for o in matches[0]['offers'] if o.get('sourceRowId') == row['id'])
            self.assertEqual(offer['applyStart'], row['offer']['applyStart'])
            self.assertEqual(offer['applyEnd'], row['offer']['applyEnd'])

    def test_tgc_general_sales_attach_only_to_exact_existing_external_show(self):
        rows = [r for r in self.observations if r.get('eventScope') == 'external']
        source = 'https://fruitszipper.asobisystem.com/live_information/detail/47463'
        performance = dict(group='KAWAII LAB.合同', eventDate='2027-01-09',
                           startTime='14:00', title='SDGs推進 TGC しずおか 2027',
                           eventScope='external', url=source, ticketType='現在受付なし')
        wrong_source = dict(performance, url='https://example.com/unrelated')
        kawacolle = dict(performance, title='KAWAII LAB. COLLECTION SHIZUOKA 2027',
                         eventDate='2027-01-10', eventScope='kawaii-lab')
        events = [performance, wrong_source, kawacolle]
        apply_verified_general_sales(events, rows)
        self.assertEqual(performance['entityType'], 'performance')
        self.assertEqual(performance['eventScope'], 'external')
        self.assertEqual([o['provider'] for o in performance['offers']],
                         ['ticket-board', 'd-ticket', 'tgc-card'])
        for offer in performance['offers']:
            self.assertEqual(offer['applyStart'], '2026-10-24T10:00')
            if offer['provider'] == 'tgc-card':
                self.assertIsNone(offer['applyEnd'])
                self.assertFalse(offer.get('deadlineVerified'))
            else:
                self.assertEqual('2027-01-08T23:59', offer['applyEnd'])
                self.assertTrue(offer['deadlineVerified'])
                self.assertEqual(offer['url'], offer['deadlineSource'])
        self.assertNotIn('offers', wrong_source)
        self.assertNotIn('offers', kawacolle)
        once = deepcopy(events)
        apply_verified_general_sales(events, rows)
        self.assertEqual(events, once)

    def test_shizuoka_closed_routes_override_stale_open_without_touching_upgrade_or_card(self):
        from apply_known_schedule_corrections import _add_tgc_shizuoka_second_upgrades
        rows = [r for r in self.observations if r['id'].startswith('verified-general-tgc-shizuoka-')]
        old = [dict(deepcopy(r['offer']), applicationStatus='open',
                    sourceObservedAt='2026-12-13T20:56:00+09:00') for r in rows]
        event = dict(group='KAWAII LAB.合同', eventScope='external', eventDate='2027-01-09',
                     startTime='14:00', title='SDGs推進 TGC しずおか 2027',
                     url=rows[0]['officialScheduleUrl'], offers=old)
        _add_tgc_shizuoka_second_upgrades([event])
        upgrades = deepcopy(event['offers'][3:])
        apply_verified_general_sales([event], rows)
        self.assertEqual(['sold_out', 'ended', 'open'],
                         [o['applicationStatus'] for o in event['offers'][:3]])
        self.assertEqual(['2027-01-08T23:59', '2027-01-08T23:59', None],
                         [o.get('applyEnd') for o in event['offers'][:3]])
        self.assertEqual(upgrades, event['offers'][3:])

    def test_newer_pia_observation_is_not_overwritten(self):
        public, _ = build_public_events(self.raw)
        apply_verified_general_sales(public, self.observations)
        event = next(e for e in public if e.get('group') == 'SWEET STEADY' and e.get('startTime') == '14:00' and e.get('eventDate') == '2026-09-21')
        offer = event['offers'][-1]
        offer.update(applicationStatus='open', sourceObservedAt='2026-09-15T10:00:00+09:00')
        apply_verified_general_sales(public, self.observations)
        self.assertEqual(offer['applicationStatus'], 'open')

    def test_exact_pia_offer_replaces_same_round_promoter_stub(self):
        row = next(r for r in self.observations if r['id'] == 'verified-general-SWEET-STEADY-2026-12-18-1830')
        public, _ = build_public_events(self.raw)
        event = next(e for e in public if e.get('group') == 'SWEET STEADY' and e.get('eventDate') == row['eventDate'])
        start = row['offer']['applyStart']
        direct = row['offer']['url']
        host = 'https://red-hot.ne.jp/play/detail.php?pid=py28632'
        event['offers'] = [
            dict(provider='pia', url=host, applyStart=start, ticketType='一般発売', sourceChannel='promoter-general-sale'),
            dict(provider='pia', url=direct, applyStart=start, ticketType='一般発売',
                 sourceObservedAt='2026-12-05T12:00:00+09:00', applicationStatus='sold_out'),
            dict(provider='lawson', url='https://l-tike.com/', applyStart=start, ticketType='一般発売'),
            dict(provider='pia', url='https://t.pia.jp/pia/ticketInformation.do?lotRlsCd=35682',
                 applyStart='2026-11-07T11:00', ticketType='プレリザーブ2次'),
        ]
        apply_verified_general_sales(public, [row])
        self.assertEqual(len(event['offers']), 3)
        exact, = [o for o in event['offers'] if o.get('url') == direct]
        self.assertEqual(exact['applyEnd'], '2026-12-13T23:59')
        self.assertEqual(exact['applicationStatus'], 'sold_out')
        self.assertIn(host, exact['urls'])
        once = deepcopy(event)
        apply_verified_general_sales(public, [row])
        self.assertEqual(event, once)

    def test_expired_hayase_sale_reclaims_timeless_promoter_replay(self):
        row = next(r for r in self.observations
                   if r['id'] == 'verified-general-FRUITS-ZIPPER-2026-12-17-1900')
        candidate = dict(provider='pia', url='https://red-hot.ne.jp/play/detail.php?pid=py28828',
                         applyStart='2026-12-11T12:00', ticketType='一般発売',
                         sourceChannel='promoter-general-sale', applicationStatus='observed',
                         sourceObservedAt='2026-12-17T09:10:18+09:00')
        cd = dict(provider='official', applicationDisplayMode='notice-only',
                  url='https://fruitszipper.asobisystem.com/news/detail/99689')
        event = dict(entityType='performance', group='FRUITS ZIPPER',
                     eventDate='2026-12-17', startTime='19:00',
                     title='FRUITS ZIPPER 早瀬ノエル 生誕祭 2026', offers=[candidate, cd])
        nonmatching = dict(event, startTime='17:30', offers=[deepcopy(candidate)])
        apply_verified_general_sales([event, nonmatching], [row])
        self.assertEqual(event['offers'], [candidate, cd])
        self.assertEqual(candidate['url'], row['offer']['url'])
        self.assertEqual(candidate['applyEnd'], '2026-12-16T23:59')
        self.assertEqual(candidate['applicationStatus'], 'ended')
        self.assertTrue(candidate['deadlineVerified'])
        self.assertNotIn('applyEnd', nonmatching['offers'][0])
        once = deepcopy(event)
        apply_verified_general_sales([event], [row])
        self.assertEqual(event, once)

    def test_furusawa_birthday_general_sale_is_registered_once(self):
        public, _ = build_public_events(self.raw)
        apply_verified_general_sales(public, self.observations)
        event = next(
            e for e in public
            if e.get('group') == 'CUTIE STREET'
            and e.get('eventDate') == '2026-11-09'
            and e.get('startTime') == '19:00'
        )
        offers = [
            offer for offer in event['offers']
            if offer.get('sourceRowId') == 'verified-general-CUTIE-STREET-2026-11-09-1900'
        ]
        self.assertEqual(len(offers), 1)
        self.assertEqual(offers[0]['applyStart'], '2026-10-24T10:00')
        self.assertEqual(offers[0]['applyEnd'], '2026-11-04T23:59')
        self.assertEqual(offers[0]['applicationStatus'], 'open')
        self.assertEqual(offers[0]['url'], 'https://t.pia.jp/pia/event/event.do?eventCd=2635640')

    def test_regular_promoter_show_and_sale_section(self):
        public, _ = build_public_events(self.raw)
        html = '<nav>一般発売</nav>' + '<p>navigation</p>' * 100 + '''
        <h3>SWEET STEADY</h3><p>お花見会 第一回</p><p>2026年9月21日</p>
        <a href="../venue/detail.php?id=1">Zepp Shinjuku (TOKYO)</a>
        <p>OPEN 13:00 START 14:00</p><h4>発売情報</h4><p>一般発売 9/12(土)10:00〜</p>
        <h4>券種・料金</h4><p>優先 FC限定 8,000円</p><h4>関連公演</h4><p>CUTIE STREET 2026年9月29日 START 18:00</p>'''
        show = parse_known_performance(html, public, date(2026,9,14))
        self.assertEqual(show['startTime'], '14:00')
        sale = extract_general_sale(BeautifulSoup(html, 'html.parser'), show['eventDate'], 'https://www.red-hot.ne.jp/')
        self.assertEqual(sale['applyStart'], '2026-09-12T10:00')
        self.assertIsNone(parse_known_performance(html.replace('START 14:00','START 15:00'), public, date(2026,9,14)))

    def test_promoter_merge_keeps_daytime_and_evening_sales_separate(self):
        rows = [dict(id=t,group='SWEET STEADY',eventDate='2026-09-21',startTime=t,ticketType='一般発売') for t in ['14:00','17:30']]
        payload={'events': []}
        self.assertEqual(merge(payload, rows), (2,0))
        self.assertEqual(len(payload['events']), 2)

    def test_sold_out_static_sale_is_hidden(self):
        block='<div class="ticket-option" data-sale-status="sold_out"><span class="ticket-copy"><b>一般発売</b><small>2026/9/12 10:00〜</small></span><a class="ticket-link" href="https://t.pia.jp/">申込先 →</a></div>'
        html=_patch_static_ticket_option(block, datetime(2026,9,14,tzinfo=ZoneInfo('Asia/Tokyo')))
        self.assertEqual(html, '')

    def test_expired_static_offer_is_hidden_but_future_offer_remains(self):
        template='<div class="ticket-option"><span class="ticket-copy"><b>FC先行</b><small>{}</small></span><a class="ticket-link" href="https://example.com/">申込先 →</a></div>'
        now=datetime(2026,9,14,tzinfo=ZoneInfo('Asia/Tokyo'))
        self.assertEqual(_patch_static_ticket_option(template.format('2026/7/23 12:00〜2026/7/26 23:59'),now),'')
        self.assertIn('受付予定',_patch_static_ticket_option(template.format('2026/9/15 12:00〜2026/9/20 23:59'),now))

if __name__ == '__main__': unittest.main()
