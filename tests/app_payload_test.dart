// Run from grey-mushaf/app with MUTASHABIHAT_DIST pointing at v8 dist/ and
// MUTASHABIHAT_V7_DIST pointing at a v7 build of the frozen 8d9ed2c checkout.
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:greymushaf/mutashabihat.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class ProofCache implements MutashabihatCache {
  CachedMutashabihat? value;
  @override
  Future<CachedMutashabihat?> read() async => value;
  @override
  Future<bool> claim(DateTime now) async => true;
  @override
  Future<void> save(CachedMutashabihat next) async => value = next;
  @override
  Future<void> close() async {}
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final dist = Platform.environment['MUTASHABIHAT_DIST'];
  test('cached real v7 upgrades to v8, drops retired ids and survives restart', () async {
    final manifest = File('$dist/version.json').readAsStringSync();
    final bytes = File('$dist/mutashabihat.json').readAsBytesSync();
    final v7Dist = Platform.environment['MUTASHABIHAT_V7_DIST'];
    expect(v7Dist, isNotNull,
        reason: 'Set MUTASHABIHAT_V7_DIST to a v7 build from 8d9ed2c');
    final cache = ProofCache()
      ..value = CachedMutashabihat(
        File('$v7Dist/version.json').readAsStringSync(),
        File('$v7Dist/mutashabihat.json').readAsBytesSync(),
      );
    var requests = 0;
    final repo = await MutashabihatRepository.open(
      assets: rootBundle,
      cache: cache,
      client: MockClient((request) async {
        requests++;
        return request.url.path.endsWith('version.json')
            ? http.Response(manifest, 200)
            : http.Response.bytes(bytes, 200);
      }),
    );
    try {
      expect(repo.data.version, 7);
      expect(repo.data.entries.length, 701);
      expect(repo.data.entries, contains('durra-baqarah-fathers-found'));
      await repo.check();
      expect(repo.data.version, 8);
      expect(repo.data.entries.length, 546);
      expect(repo.data.entries, isNot(contains('durra-baqarah-fathers-found')));
      expect(repo.data.byWord.values.expand((ids) => ids),
          isNot(contains('durra-baqarah-fathers-found')));
      expect(requests, 2);
      expect(cache.value!.bytes, bytes);
      final forged = jsonDecode(utf8.decode(bytes)) as Map<String, dynamic>;
      forged['by_word']['1:1:1'] = ['nonexistent'];
      expect(() => MutashabihatData.decode(jsonEncode(forged), repo.texts, repo.index),
          throwsFormatException);
    } finally {
      await repo.close();
    }
    final restarted = await MutashabihatRepository.open(
      assets: rootBundle,
      cache: cache,
      client: MockClient((_) async => throw StateError('restart must use cache')),
    );
    try {
      expect(restarted.data.version, 8);
      expect(restarted.data.entries.length, 546);
      expect(restarted.data.entries, isNot(contains('durra-baqarah-fathers-found')));
      print('V8_APP_PROOF cached_v7=701 version=8 entries=546 requests=$requests '
          'bytes=${bytes.length} indexes_and_cells=validated cached_restart=8');
    } finally {
      await restarted.close();
    }
  }, skip: dist == null ? 'Set MUTASHABIHAT_DIST to the generated dist directory' : false);
}
