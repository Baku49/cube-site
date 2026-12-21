#!/usr/bin/env python3
"""Build Japanese MetaCube combos from the current Commander Spellbook export.

Every prerequisite, step and mana requirement is rebuilt from the current raw
text. Translation dictionaries, rather than an old combo with the same ID, are
the reusable source. --strict never replaces the output if any translation or
card-list validation is incomplete. --untranslated-output writes diagnostics
even when strict validation fails.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'docs' / 'metacube' / 'data'
ZONE = {'B': '戦場', 'H': '手札', 'G': '墓地', 'C': '統率領域',
        'E': '追放領域', 'L': 'ライブラリー'}
SYM = {'W': '白', 'U': '青', 'B': '黒', 'R': '赤', 'G': '緑',
       'C': '◇', 'T': 'T', 'X': 'X', 'S': '氷', 'P': 'Φ'}
STATE_FIELDS = {
    'bf': ('battlefieldCardState', 'B'),
    'gy': ('graveyardCardState', 'G'),
    'lib': ('libraryCardState', 'L'),
    'ex': ('exileCardState', 'E'),
}
# Template names are noun phrases. Locations and quantities come from the API,
# never from assumptions embedded in their Japanese names.
REQ = {
    'Haste Enabler': '速攻を与える手段',
    'Persist Creature': '頑強を持つクリーチャー',
    'Creature that earthbends on entering': '戦場に出たときに土の技を行うクリーチャー',
    'Card that Animates an Artifact': 'アーティファクトをクリーチャー化するカード',
    'Mana Dork or Mana Dork Creator': 'マナ・クリーチャー、またはそれを生成するカード',
    'Creature with "When this creature ETBs, create 2+ creature tokens"': '「戦場に出たとき、クリーチャー・トークンを2体以上生成する」クリーチャー',
    'Artifact / Creature with "{T}: Add Mana" that can tap upon ETB (Mana Rock)': '戦場に出てすぐタップできる「(T)：マナを加える」を持つアーティファクトかクリーチャー（マナ・ロック）',
    'Artifact Castable for {0} that survives': '(0)で唱えられ、戦場に残り続けるアーティファクト',
    'Artifact Creature with Mana Cost Equal to {0}': 'マナ・コストが(0)のアーティファクト・クリーチャー',
    'Artifact Land': 'アーティファクト・土地',
    'Card That Copies a Creature': 'クリーチャーをコピーするカード',
    'Card that Earthbends': '土の技を行うカード',
    'Card with "The Ring tempts you"': '「指輪があなたを誘惑する」を持つカード',
    'Creature Castable for One Colored Mana': '色マナ1点で唱えられるクリーチャー',
    'Creature with MV<=1': 'マナ総量が1以下のクリーチャー',
    'Creature with MV<=1 and Power>=3': 'マナ総量が1以下でパワーが3以上のクリーチャー',
    "Effects that Alter a Creature's Power/Toughness (Anthem Effects)": 'クリーチャーのパワーやタフネスを変える効果（全体強化など）',
    'Extra Turn Spell - GY on Resolution': '解決時に墓地に置かれる追加ターン呪文',
    'Instant or Sorcery that untaps a Creature': 'クリーチャーをアンタップするインスタントかソーサリー',
    'Land with Cycling Cost that can be paid using one colored mana': '色マナ1点で支払えるサイクリング・コストを持つ土地',
    'Man-Land that Enters Untapped': 'アンタップ状態で戦場に出る、クリーチャー化できる土地',
    'Noncreature Artifact Castable for {0}': '(0)で唱えられるクリーチャーでないアーティファクト',
    'Noncreature permanent castable for {0}': '(0)で唱えられるクリーチャーでないパーマネント',
    'Permanent Castable for {C}{C}': '(◇)(◇)で唱えられるパーマネント',
    'Permanent castable for {0} that survives': '(0)で唱えられる、戦場に残り続けるパーマネント',
    'Permanent with Affinity and a Generic Mana Cost': '親和と不特定マナ・コストを持つパーマネント',
    'Spell with Buyback (Mana Payments Only)': 'マナのみで支払えるバイバックを持つ呪文',
}
STATE = {
    'without summoning sickness': '{X}が召喚酔いしていない。',
    'is a creature without summoning sickness': '{X}がクリーチャーであり、召喚酔いしていない。',
    'attached to a creature you control': '{X}が自軍クリーチャーについている。',
    'attached to the mana-producing creature': '{X}がマナを生み出すクリーチャーについている。',
    'attached to [creature]': '{X}がクリーチャーについている。',
    'is paired with another creature': '{X}が他のクリーチャーと組んでいる。',
    'with two or more +1/+1 counters on it': '{X}に+1/+1カウンターが2個以上置かれている。',
    'with Walk-in Closet unlocked': '{X}の《収納室》側が開放されている。',
    'not copying anything': '{X}が何もコピーしていない。',
    'exiled by Isochron Scepter': '{X}が《等時の王笏》によって追放されている。',
    'exiled by Panoptic Mirror': '{X}が《一望の鏡》によって追放されている。',
    'is prepared': '{X}が準備済状態である。',
    'with three or more +1/+1 counters on it': '{X}に+1/+1カウンターが3個以上置かれている。',
    'with three or more charge counters on it': '{X}に蓄積カウンターが3個以上置かれている。',
    'without summoning sickness and with a +1/+1 counter on it': '{X}が召喚酔いしておらず、+1/+1カウンターが置かれている。',
}


def read_json(path):
    with Path(path).open(encoding='utf-8') as stream:
        return json.load(stream)


def write_json(path, value):
    """Replace a file only after its complete JSON has been written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
                mode='w', encoding='utf-8', dir=path.parent,
                prefix='.' + path.name + '.', suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=1)
            stream.write('\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


class Diagnostics:
    def __init__(self):
        self.untranslated = {}
        self.errors = {}

    def add(self, collection, kind, text, combo_id=None, **details):
        key = (kind, str(text), json.dumps(details, sort_keys=True))
        entry = collection.setdefault(
            key, {'kind': kind, 'text': str(text), 'comboIds': [], **details})
        if combo_id is not None and str(combo_id) not in entry['comboIds']:
            entry['comboIds'].append(str(combo_id))

    def untranslated_text(self, kind, text, combo_id):
        self.add(self.untranslated, kind, text, combo_id)

    def error(self, kind, text, combo_id=None, **details):
        self.add(self.errors, kind, text, combo_id, **details)

    def report(self, combo_count):
        missing = list(self.untranslated.values())
        errors = list(self.errors.values())
        return {
            'summary': {
                'comboCount': combo_count,
                'untranslatedCount': len(missing),
                'validationErrorCount': len(errors),
                'untranslatedByKind': dict(Counter(x['kind'] for x in missing)),
                'errorsByKind': dict(Counter(x['kind'] for x in errors)),
            },
            'untranslated': missing,
            'validationErrors': errors,
        }


def conv_mana(text):
    def replace(match):
        return '(' + '/'.join(
            part if part.isdigit() else SYM.get(part, part)
            for part in match.group(1).split('/')) + ')'
    return re.sub(r'\{([^}]+)\}', replace, text or '').replace(
        ' plus commander tax if applicable', '（必要なら統率者税を追加）')


def build_combos(raw, card_data, overrides, translations, features, updated):
    if not isinstance(raw, list):
        raise ValueError('--raw must contain a JSON array of slimmed variants')
    diagnostics = Diagnostics()
    cards = card_data['cards']
    byname, byface, available = {}, {}, Counter()
    for card in cards:
        name = card['name']
        byname.setdefault(name, card)
        for face in name.split(' // '):
            byface.setdefault(face, card)
        for face in card.get('faces') or []:
            byface.setdefault(face['name'], card)
        count = card.get('count', 1)
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            diagnostics.error('invalid_card_count', name, value=count)
        else:
            available[name] += count
    if not card_data.get('revisionId'):
        diagnostics.error('missing_cards_revision', 'cards.json has no revisionId')

    def lookup(name):
        return byname.get(name) or byface.get(name) or byface.get(name.split(' // ')[0])

    def override(card):
        return overrides.get(f"{card['set']}:{card['cn']}", {})

    def japanese(card):
        if override(card).get('name'):
            return override(card)['name']
        if card.get('printed_name'):
            return card['printed_name']
        if card.get('faces'):
            return ' // '.join(face.get('printed_name') or face['name']
                               for face in card['faces'])
        return card['name']

    def picture(card):
        return (override(card).get('img') or card.get('img') or
                (card.get('faces') and card['faces'][0].get('img')) or '')

    def reference_key(name):
        return re.sub(r'\s+', ' ', name.replace(' & ', ' and ').strip()).casefold()

    def reference_resolver(uses, combo_id):
        """Resolve short English names against this combo, not a global guess."""
        aliases, owners = {}, {}
        for use in uses:
            card = lookup(use.get('name', ''))
            if not card:
                continue
            full_en, full_ja = card['name'], japanese(card)
            en_faces, ja_faces = full_en.split(' // '), full_ja.split(' // ')
            labels = {full_en: full_ja}
            for face_index, face in enumerate(en_faces):
                labels[face] = (ja_faces[face_index] if len(ja_faces) == len(en_faces)
                                else full_ja if face_index == 0 else face)
            for face in card.get('faces') or []:
                labels[face['name']] = face.get('printed_name') or labels.get(face['name'], face['name'])
            for name, label in labels.items():
                parts = name.split(',')[0].split()
                candidates = {name}
                if ' // ' in name:
                    aliases.setdefault(reference_key(name), set()).add(label)
                    owners.setdefault(reference_key(name), set()).add(full_en)
                    continue
                candidates.add(name.split(',')[0])
                if name.startswith('The '):
                    candidates.add(name[4:])
                if parts:
                    candidates.add(parts[0])
                    candidates.add(parts[-1])
                if len(parts) >= 2:
                    candidates.add(' '.join(parts[:2]))
                if name == 'Auriok Salvagers':
                    candidates.add('Auriok Salvager')
                for alias in candidates:
                    aliases.setdefault(reference_key(alias), set()).add(label)
                    owners.setdefault(reference_key(alias), set()).add(full_en)

        def resolve(text):
            def replace(match):
                name = match.group(1)
                if not re.search(r'[A-Za-z]', name):
                    return match.group(0)
                possible = aliases.get(reference_key(name), set())
                if len(possible) == 1:
                    return '《' + next(iter(possible)) + '》'
                physical_cards = owners.get(reference_key(name), set())
                if len(physical_cards) == 1:
                    return '《' + japanese(byname[next(iter(physical_cards))]) + '》'
                card = lookup(name)
                if card and not possible:
                    return '《' + japanese(card) + '》'
                explicit = translations.get('card:' + name)
                if explicit:
                    return '《' + explicit + '》'
                diagnostics.untranslated_text('card_reference', name, combo_id)
                return match.group(0)
            return re.sub(r'《([^》]+)》', replace, text)
        return resolve

    def translated(text, kind, combo_id):
        result = translations.get(text)
        if result:
            return result, False
        diagnostics.untranslated_text(kind, text, combo_id)
        return text, True

    def quantity(item, combo_id, kind):
        value = item.get('quantity', 1)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            diagnostics.error('invalid_quantity', item.get('name', kind), combo_id,
                              ingredientKind=kind, quantity=value)
            return 1
        return value

    def ingredient(item, combo_id, kind):
        count = quantity(item, combo_id, kind)
        zones = item.get('zones', item.get('zoneLocations'))
        if isinstance(zones, str):
            zones = [zones]
        if not isinstance(zones, list) or not zones:
            diagnostics.error('missing_zones', item.get('name', kind), combo_id,
                              ingredientKind=kind)
            zones = []
        for zone in zones:
            if zone not in ZONE:
                diagnostics.untranslated_text('zone', zone, combo_id)
        commander = item.get('cmd', item.get('mustBeCommander', False))
        if not isinstance(commander, bool):
            diagnostics.error('invalid_commander_flag', item.get('name', kind),
                              combo_id, value=commander)
            commander = False
        states = {
            short: item.get(short, item.get(long)) or ''
            for short, (long, _) in STATE_FIELDS.items()
        }
        return count, zones, commander, states

    def initial(label, count, zones, commander):
        subject = label + (f'（{count}枚）' if count != 1 else '')
        location = ('または'.join(ZONE.get(z, z) for z in zones) + 'にある'
                    if zones else '初期領域が未指定')
        return subject + ('が統率者であり、' if commander else 'が') + location + '。'

    def state_lines(label, states, combo_id):
        result = []
        for field, text in states.items():
            if not text:
                continue
            rendered = translations.get(text) or STATE.get(text)
            missing = False
            if rendered:
                rendered = (rendered.replace('{X}', label) if '{X}' in rendered
                            else label + '：' + rendered)
            else:
                for prefix, suffix in (
                        ('attached to ', 'についている。'),
                        ('as a copy of ', 'のコピーである。'),
                        ('is paired with ', 'と組んでいる。')):
                    if text.startswith(prefix):
                        target_name = text[len(prefix):]
                        target = lookup(target_name)
                        target_ja = japanese(target) if target else translations.get(target_name)
                        if target_ja:
                            rendered = label + 'が《' + target_ja + '》' + suffix
                        break
                if not rendered:
                    diagnostics.untranslated_text('state', text, combo_id)
                    rendered, missing = label + '：' + text, True
            line = {'t': ZONE[STATE_FIELDS[field][1]] + 'での条件：' + rendered}
            if missing:
                line['en'] = True
            result.append(line)
        return result

    def mana_text(text, combo_id):
        if not text:
            return '', False
        if translations.get(text):
            return conv_mana(translations[text]), False
        symbols = re.findall(r'\{([^}]+)\}', text)
        known_symbols = all(
            part.isdigit() or part in SYM
            for symbol in symbols for part in symbol.split('/'))
        remainder = re.sub(r'\{[^}]+\}', '', text).replace(
            ' plus commander tax if applicable', '').strip()
        if not remainder and known_symbols:
            return conv_mana(text), False
        diagnostics.untranslated_text('mana', text, combo_id)
        return conv_mana(text), True

    combos, seen_ids = [], set()
    for combo in raw:
        combo_id = combo.get('id')
        if combo_id is None or combo_id == '':
            diagnostics.error('missing_combo_id', 'A raw variant has no id')
        if str(combo_id) in seen_ids:
            diagnostics.error('duplicate_combo_id', combo_id, combo_id)
        seen_ids.add(str(combo_id))
        if combo.get('status') not in (None, 'OK'):
            diagnostics.error('unapproved_combo_status', combo.get('status'), combo_id)
        combo_cards, requirements, extra_pre = [], [], []
        required_counts = Counter()
        if not combo.get('uses'):
            diagnostics.error('empty_uses', 'A combo has no explicit cards', combo_id)
        for use in combo.get('uses') or []:
            name = use.get('name', '')
            card = lookup(name)
            count, zones, commander, states = ingredient(use, combo_id, 'card')
            if card:
                japanese_name = japanese(card)
                required_counts[card['name']] += count
            else:
                japanese_name = name
                diagnostics.error('missing_card', name, combo_id, quantity=count)
            label = f'《{japanese_name}》'
            combo_cards.append({
                'en': name, 'ja': japanese_name, 'img': picture(card) if card else '',
                'init': initial(label, count, zones, commander),
                'quantity': count, 'zones': zones, 'commander': commander,
                'states': states,
            })
            extra_pre.extend(state_lines(label, states, combo_id))
        for name, required in required_counts.items():
            if required > available[name]:
                diagnostics.error('insufficient_card_quantity', name, combo_id,
                                  required=required, available=available[name])
        for requirement in combo.get('requires') or []:
            name = requirement.get('name') or requirement.get('template', {}).get('name', '')
            count, zones, commander, states = ingredient(requirement, combo_id, 'template')
            japanese_name = translations.get(name) or REQ.get(name)
            missing = not bool(japanese_name)
            if missing:
                diagnostics.untranslated_text('template', name, combo_id)
                japanese_name = name
            label = f'「{japanese_name}」に該当するカード'
            init = initial(label, count, zones, commander)
            precondition = {'t': init}
            if missing:
                precondition['en'] = True
            extra_pre.append(precondition)
            extra_pre.extend(state_lines(label, states, combo_id))
            requirements.append({
                'en': name, 'ja': japanese_name, 'quantity': count,
                'zones': zones, 'commander': commander, 'states': states,
                'init': init, 'templateId': requirement.get('template', {}).get('id'),
            })
        results = []
        for produced in combo.get('produces') or []:
            name = produced['name']
            value = translations.get(name) or features.get(name)
            if not value:
                diagnostics.untranslated_text('result', name, combo_id)
                value = name
            count = quantity(produced, combo_id, 'result')
            results.append(value if count == 1 else f'{value}（数量：{count}）')
        pre, steps = [], []
        for field in ('notable', 'easy'):
            for line in (combo.get(field) or '').splitlines():
                line = line.strip()
                if line:
                    value, missing = translated(line, 'precondition', combo_id)
                    pre.append({'t': value, **({'en': True} if missing else {})})
        pre.extend(extra_pre)
        for line in (combo.get('desc') or '').splitlines():
            line = line.strip()
            if line:
                value, missing = translated(line, 'step', combo_id)
                steps.append({'t': value, **({'en': True} if missing else {})})
        if not steps:
            diagnostics.error('empty_steps', 'A combo has no steps', combo_id)
        mana, mana_untranslated = mana_text(combo.get('mana') or '', combo_id)
        resolve_references = reference_resolver(combo.get('uses') or [], combo_id)
        for line in pre + steps:
            line['t'] = resolve_references(line['t'])
        mana = resolve_references(mana)
        combos.append({
            'id': combo_id, 'cards': combo_cards, 'requirements': requirements,
            'identity': combo.get('identity') or '', 'mv': combo.get('mv') or 0,
            'mana': mana, **({'manaEn': True} if mana_untranslated else {}),
            'results': results, 'pre': pre, 'steps': steps,
            'pop': combo.get('pop') or 0,
        })
    output = {
        'updated': updated,
        'source': 'Commander Spellbook',
        'sourceUrl': 'https://commanderspellbook.com/',
        'cardsRevisionId': card_data.get('revisionId'),
        'note': 'Commander Spellbook の最新データを日本語化したもの。初期状態・必要枚数・前提条件を満たす必要があります。',
        'combos': combos,
    }
    report = diagnostics.report(len(combos))
    report['cardsRevisionId'] = card_data.get('revisionId')
    return output, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--raw', required=True)
    parser.add_argument('--tr', nargs='*', default=[])
    parser.add_argument('--feat', required=True)
    parser.add_argument('--date', required=True)
    parser.add_argument('--cards', type=Path, default=DATA / 'cards.json')
    parser.add_argument('--overrides', type=Path, default=DATA / 'overrides.json')
    parser.add_argument('--output', type=Path, default=DATA / 'combos.json')
    parser.add_argument('--untranslated-output', type=Path)
    parser.add_argument('--source-metadata', type=Path,
                        help='Acquisition manifest for the pinned source snapshot')
    parser.add_argument('--strict', action='store_true',
                        help='Refuse output when translations or card validation are incomplete')
    args = parser.parse_args(argv)
    if args.untranslated_output and args.untranslated_output.resolve() == args.output.resolve():
        parser.error('--output and --untranslated-output must be different files')
    translations = {}
    for path in args.tr:
        translations.update(read_json(path))
    output, report = build_combos(
        read_json(args.raw), read_json(args.cards), read_json(args.overrides),
        translations, read_json(args.feat), args.date)
    if args.source_metadata:
        metadata = read_json(args.source_metadata)
        if metadata.get('poolRevisionId') != output['cardsRevisionId']:
            parser.error('Source snapshot and cards.json have different revisions')
        output['sourceTimestamp'] = metadata.get('timestamp')
        output['sourceVersion'] = metadata.get('version')
        output['sourceSnapshotUrl'] = metadata.get('bulkSource')
        output['poolCardCount'] = metadata.get('poolQuantity')
        output['poolUniqueCardCount'] = metadata.get('poolUnique')
        output['sourceReview'] = metadata.get('publicationReview', {})
    if args.untranslated_output:
        write_json(args.untranslated_output, report)
    summary = report['summary']
    print('combos', summary['comboCount'], 'untranslated', summary['untranslatedCount'],
          'validation_errors', summary['validationErrorCount'])
    if args.strict and (report['untranslated'] or report['validationErrors']):
        print('Strict validation failed; the combo output was not changed.')
        return 1
    write_json(args.output, output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
