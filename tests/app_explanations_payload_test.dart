import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:greymushaf/mutashabihat.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

import 'app_payload_test.dart' show ProofCache;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('schema-1 reader downloads explained v10 from cached v9', () async {
    final oldDir = Platform.environment['MUTASHABIHAT_V9_DIST'];
    final newDir = Platform.environment['MUTASHABIHAT_V10_DIST'];
    expect(oldDir, isNotNull, reason: 'Provide the frozen v9 dist');
    expect(newDir, isNotNull, reason: 'Provide an explained v10 dist');

    final oldManifest = File('$oldDir/version.json').readAsStringSync();
    final oldBytes = File('$oldDir/mutashabihat.json').readAsBytesSync();
    final manifest = File('$newDir/version.json').readAsStringSync();
    final bytes = File('$newDir/mutashabihat.json').readAsBytesSync();
    final decoded = jsonDecode(utf8.decode(bytes)) as Map<String, dynamic>;
    final entries = decoded['entries'] as List<dynamic>;
    expect(
      entries.any((e) => (e['explanations'] as List?)?.isNotEmpty ?? false),
      isTrue,
    );
    expect(bytes.length, lessThanOrEqualTo(10000000));
    expect(decoded['schema'], 1);
    expect(decoded['version'], 10);

    final cache = ProofCache()
      ..value = CachedMutashabihat(oldManifest, Uint8List.fromList(oldBytes));
    final requests = <String>[];
    final repo = await MutashabihatRepository.open(
      assets: rootBundle,
      cache: cache,
      client: MockClient((request) async {
        requests.add(request.url.path);
        return request.url.path.endsWith('version.json')
            ? http.Response(manifest, 200)
            : http.Response.bytes(bytes, 200);
      }),
    );
    try {
      expect(repo.data.version, 9);
      expect(repo.data.entries.length, 591);
      final previous = repo.data;
      await repo.check();
      expect(repo.data.version, 10);
      expect(repo.data.byWord, previous.byWord);
      expect(repo.data.entries.keys.toList(), previous.entries.keys.toList());
      for (final id in previous.entries.keys) {
        final before = previous.entries[id]!;
        final after = repo.data.entries[id]!;
        expect(after.length, before.length, reason: id);
        for (var i = 0; i < before.length; i++) {
          expect(after[i].ayah, before[i].ayah, reason: id);
          expect(after[i].ranges, before[i].ranges, reason: id);
          expect(after[i].diff, before[i].diff, reason: id);
        }
      }
      expect(requests, [
        endsWith('/version.json'),
        endsWith('/releases/10/mutashabihat.json'),
      ]);
      expect(cache.value!.bytes, bytes);
    } finally {
      await repo.close();
    }

    final restarted = await MutashabihatRepository.open(
      assets: rootBundle,
      cache: cache,
      client: MockClient((_) async => throw StateError('Expected cached v10')),
    );
    try {
      expect(restarted.data.version, 10);
      expect(restarted.data.entries.length, 591);
    } finally {
      await restarted.close();
    }
    print(
      'V10_APP_PROOF entries=591 bytes=${bytes.length} '
      'margin=${10000000 - bytes.length} cached_restart=10',
    );
  });
}
