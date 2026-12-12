/// Verifies an EIP-712 signed object, optionally with the extra checks the
/// EAS SDK makes on an EAS off-chain attestation.
///
/// Default mode uses only EIP-712. It reads `domain`, `types`, `primaryType`,
/// `message` and `signature`, rebuilds the EIP-712 digest, and recovers the
/// address that signed it. An EAS off-chain attestation file nests these under
/// `sig`; the EAS additions around them (`signer`, `uid`) are not used.
///
/// `--eas` mode adds the checks of the EAS SDK's
/// `Offchain.verifyOffchainAttestationSignature` (eas-sdk 2.10):
///   1. `message.version` is a JSON number naming a supported envelope (1, 2)
///   2. `domain` is exactly {name: "EAS Attestation", version, chainId,
///      verifyingContract}, on the expected chain and EAS contract
///   3. `primaryType` is "Attest" and `types.Attest` is the envelope's type
///   4. `uid` equals the UID recomputed from the message
///   5. the attester is not the zero address
///   6. the signature recovers to the attester
/// Like the EAS SDK, it does not check expiry or revocation; it reports expiry
/// for information and cannot check revocation without an RPC endpoint.
///
/// The attester to check against is `--expect` if given, otherwise the file's
/// `signer` field. The EAS SDK verifier also takes the attester from its
/// caller, and easscan passes the file's `signer`. A file's own `signer` is a
/// claim, not a trust anchor: a tampered file can carry a matching `signer`.
///
/// Usage: dart run bin/eip712_verify.dart <file.json> [--eas]
///          [--expect 0xADDRESS] [--chain-id N] [--eas-contract 0xADDRESS]
library;

import 'dart:convert';
import 'dart:io';

import 'package:blockchain_utils/blockchain_utils.dart';

void main(List<String> args) {
  String? opt(String name) {
    final i = args.indexOf(name);
    return i >= 0 && i + 1 < args.length ? args[i + 1] : null;
  }

  if (args.isEmpty || args.first.startsWith('--')) {
    stderr.writeln('Usage: eip712_verify <file.json> [--eas] [--expect 0xADDRESS] '
        '[--chain-id N] [--eas-contract 0xADDRESS]');
    exit(64);
  }
  final expected = opt('--expect');

  try {
    final root = jsonDecode(File(args.first).readAsStringSync()) as Map<String, dynamic>;
    // EAS wraps the EIP-712 object in `sig`; plain EIP-712 typed data has it at the top level.
    final typed = (root['sig'] ?? root) as Map<String, dynamic>;
    final attester = expected ?? root['signer'] as String?;
    final source = expected != null ? '--expect' : 'the file\'s "signer" field: a claim, not a trust check';

    if (args.contains('--eas')) {
      final chainArg = opt('--chain-id');
      final ok = EasOffchain.verify(
        typed,
        attester: attester,
        attesterSource: source,
        chainId: chainArg == null ? null : BigInt.parse(chainArg),
        easContract: opt('--eas-contract'),
      );
      exit(ok ? 0 : 1);
    }

    final result = Eip712.verify(typed);
    stdout.writeln('primaryType:       ${typed['primaryType']}');
    stdout.writeln('domain:            ${jsonEncode(typed['domain'])}');
    stdout.writeln('digest:            0x${BytesUtils.toHexString(result.digest)}');
    stdout.writeln('recovered signer:  ${result.signer}');
    if (result.unsignedFields.isNotEmpty) {
      stdout.writeln('not signed:        message.${result.unsignedFields.join(', message.')} (ignored)');
    }

    if (attester == null) {
      stdout.writeln('\nNo signer to compare with. The signature is well formed; whether '
          '${result.signer} is someone you trust is up to you.');
      exit(0);
    }
    final ok = attester.toLowerCase() == result.signer.toLowerCase();
    stdout.writeln('expected signer:   $attester (from $source)');
    stdout.writeln(ok ? '\nVALID: signed by $attester' : '\nINVALID: signature was not made by $attester');
    exit(ok ? 0 : 1);
  } on FormatException catch (e) {
    stderr.writeln('ERROR: ${e.message}');
    exit(2);
  }
}

/// The EAS SDK's off-chain attestation checks, on top of [Eip712].
class EasOffchain {
  /// EAS contract per chain ID, copied from location-protocol-dart
  /// `lib/src/config/chain_config.dart`. Override with --eas-contract.
  static const easContracts = {
    1: '0xA1207F3BBa224E2c9c3c6D5aF63D0eb1582Ce587',
    10: '0x4200000000000000000000000000000000000021',
    40: '0x9898C3FF2fdCA9E734556fC4BCCd5b9239218155',
    130: '0x4200000000000000000000000000000000000021',
    137: '0x5E634ef5355f45A855d02D66eCD687b1502AF790',
    1868: '0x4200000000000000000000000000000000000021',
    8453: '0x4200000000000000000000000000000000000021',
    42161: '0xbD75f629A22Dc1ceD33dDA0b68c546A1c035c458',
    42170: '0x6d3dC0Fe5351087E3Af3bDe8eB3F7350ed894fc3',
    42220: '0x72E1d8ccf5299fb36fEfD8CC4394B8ef7e98Af92',
    57073: '0x4200000000000000000000000000000000000021',
    59144: '0xaEF4103A04090071165F78D45D83A0C0782c2B2a',
    80002: '0xb101275a60d8bfb14529C421899aD7CA1Ae5B5Fc',
    81457: '0x4200000000000000000000000000000000000021',
    84532: '0x4200000000000000000000000000000000000021',
    421614: '0x2521021fc8BF070473E1e1801D3c7B4aB701E1dE',
    534351: '0xaEF4103A04090071165F78D45D83A0C0782c2B2a',
    534352: '0xC47300428b6AD2c7D03BB76D05A176058b47E6B0',
    763373: '0x4200000000000000000000000000000000000021',
    11155111: '0xC2679fBD37d54388Ce493F1DB75320D236e1815e',
    11155420: '0x4200000000000000000000000000000000000021',
  };

  /// The signed `Attest` fields per envelope version, from the EAS SDK's
  /// OFFCHAIN_ATTESTATION_TYPES. Legacy (version 0) envelopes are not supported.
  static const _attestFields = {
    1: ['version:uint16', 'schema:bytes32', 'recipient:address', 'time:uint64', 'expirationTime:uint64',
        'revocable:bool', 'refUID:bytes32', 'data:bytes'],
    2: ['version:uint16', 'schema:bytes32', 'recipient:address', 'time:uint64', 'expirationTime:uint64',
        'revocable:bool', 'refUID:bytes32', 'data:bytes', 'salt:bytes32'],
  };

  static bool verify(
    Map<String, dynamic> typed, {
    required String? attester,
    required String attesterSource,
    BigInt? chainId,
    String? easContract,
  }) {
    var allOk = true;
    void check(String label, bool ok, [String detail = '']) {
      allOk &= ok;
      stdout.writeln('${ok ? 'PASS' : 'FAIL'}  $label${detail.isEmpty ? '' : ': $detail'}');
    }

    final domain = Eip712._map(typed['domain'], 'domain');
    final message = Eip712._map(typed['message'], 'message');

    // 1. Envelope version. The EAS SDK selects the envelope with a strict
    //    comparison, so "2" (a string) is rejected as an unsupported version.
    final version = message['version'];
    final versionOk = version is int && _attestFields.containsKey(version);
    check('envelope version', versionOk,
        versionOk ? '$version' : 'message.version must be the JSON number 1 or 2, got ${jsonEncode(version)}');
    if (!versionOk) return _finish(false);

    // 2. Domain. chainId may be a number or a decimal string.
    final fileChain = Eip712._integer(domain['chainId'], 'domain.chainId');
    final wantChain = chainId ?? fileChain;
    final wantContract = easContract ?? easContracts[wantChain.toInt()];
    final keysOk = domain.keys.toSet().containsAll(['name', 'version', 'chainId', 'verifyingContract']) &&
        domain.length == 4;
    check('domain fields', keysOk, keysOk ? '' : 'expected exactly name, version, chainId, verifyingContract');
    check('domain name', domain['name'] == 'EAS Attestation', jsonEncode(domain['name']));
    check('domain chain', fileChain == wantChain,
        'file $fileChain, expected $wantChain${chainId == null ? ' (taken from the file; pass --chain-id to require one)' : ''}');
    if (wantContract == null) {
      check('domain EAS contract', false, 'no known EAS contract for chain $wantChain; pass --eas-contract');
    } else {
      final got = domain['verifyingContract'];
      check('domain EAS contract', got is String && got.toLowerCase() == wantContract.toLowerCase(),
          'file $got, expected $wantContract');
    }

    // 3. primaryType and types. A types.EIP712Domain entry is tolerated.
    check('primaryType', typed['primaryType'] == 'Attest', jsonEncode(typed['primaryType']));
    final types = Eip712._map(typed['types'], 'types');
    final attest = types['Attest'];
    final gotFields = attest is List ? [for (final f in attest) '${(f as Map)['name']}:${f['type']}'] : <String>[];
    final typesOk = gotFields.join(',') == _attestFields[version]!.join(',') &&
        types.keys.every((k) => k == 'Attest' || k == 'EIP712Domain');
    check('types', typesOk, typesOk ? 'Attest matches envelope version $version' : 'Attest is $gotFields');

    // 4. UID.
    final uid = typed['uid'];
    final computed = '0x${BytesUtils.toHexString(_uid(version, message))}';
    check('uid', uid is String && uid.toLowerCase() == computed,
        uid == computed ? computed : 'file $uid, computed $computed');

    // 5 and 6. Attester and signature.
    final zero = '0x${'0' * 40}';
    check('attester', attester != null && attester.toLowerCase() != zero,
        attester == null ? 'none given; pass --expect' : '$attester (from $attesterSource)');
    final recovered = Eip712.verify(typed).signer;
    check('signature', attester != null && recovered.toLowerCase() == attester.toLowerCase(),
        'recovered $recovered');

    // Not part of the EAS SDK check.
    final exp = Eip712._integer(message['expirationTime'], 'message.expirationTime');
    final now = BigInt.from(DateTime.now().millisecondsSinceEpoch ~/ 1000);
    stdout.writeln('INFO  expiry: ${exp == BigInt.zero ? 'never expires' : exp > now ? 'expires at $exp' : 'EXPIRED at $exp'}');
    stdout.writeln('INFO  revocation: not checked (needs an RPC call to the EAS contract)');
    return _finish(allOk);
  }

  static bool _finish(bool ok) {
    stdout.writeln(ok ? '\nVALID EAS off-chain attestation' : '\nINVALID EAS off-chain attestation');
    return ok;
  }

  /// Offchain.getOffchainUID: keccak256 of the tightly packed fields. The
  /// schema UID is packed as the UTF-8 bytes of its hex string, as EAS does.
  static List<int> _uid(int version, Map<String, dynamic> m) {
    List<int> uint(Object? v, int bytes, String name) {
      final hex = Eip712._integer(v, 'message.$name').toRadixString(16).padLeft(bytes * 2, '0');
      if (hex.length > bytes * 2) throw FormatException('message.$name is too large');
      return BytesUtils.fromHexString(hex);
    }

    final revocable = m['revocable'];
    if (revocable is! bool) throw const FormatException('message.revocable must be true or false');
    return QuickCrypto.keccack256Hash([
      ...uint(version, 2, 'version'),
      ...utf8.encode(m['schema'] as String),
      ...Eip712._hex(m['recipient'], 'message.recipient'),
      ...List.filled(20, 0), // attester: always the zero address in the UID
      ...uint(m['time'], 8, 'time'),
      ...uint(m['expirationTime'], 8, 'expirationTime'),
      revocable ? 1 : 0,
      ...Eip712._hex(m['refUID'], 'message.refUID'),
      ...Eip712._hex(m['data'], 'message.data'),
      if (version == 2) ...Eip712._hex(m['salt'], 'message.salt'),
      0, 0, 0, 0, // uint32 bump, always 0
    ]);
  }
}

class VerifyResult {
  final List<int> digest;
  final String signer;
  final List<String> unsignedFields;
  VerifyResult(this.digest, this.signer, this.unsignedFields);
}

/// A minimal EIP-712 implementation (https://eips.ethereum.org/EIPS/eip-712).
class Eip712 {
  /// The EIP712Domain fields, in the order EIP-712 defines. Only the fields
  /// present in `domain` are part of the domain type, so the type can be
  /// derived and a `types.EIP712Domain` entry is optional.
  static const _domainFields = {
    'name': 'string',
    'version': 'string',
    'chainId': 'uint256',
    'verifyingContract': 'address',
    'salt': 'bytes32',
  };

  final Map<String, List<({String name, String type})>> types;
  Eip712._(this.types);

  static VerifyResult verify(Map<String, dynamic> typed) {
    final domain = _map(typed['domain'], 'domain');
    final message = _map(typed['message'], 'message');
    final primaryType = typed['primaryType'];
    if (primaryType is! String) throw const FormatException('primaryType is missing');

    final types = <String, List<({String name, String type})>>{};
    _map(typed['types'], 'types').forEach((name, fields) {
      if (name == 'EIP712Domain') return; // derived from `domain` below
      types[name] = [
        for (final f in fields as List)
          (name: (f as Map)['name'] as String, type: f['type'] as String),
      ];
    });
    types['EIP712Domain'] = [
      for (final e in _domainFields.entries)
        if (domain.containsKey(e.key)) (name: e.key, type: e.value),
    ];
    if (!types.containsKey(primaryType)) {
      throw FormatException('types has no definition for primaryType "$primaryType"');
    }

    final eip = Eip712._(types);
    final digest = QuickCrypto.keccack256Hash([
      0x19,
      0x01,
      ...eip.hashStruct('EIP712Domain', domain),
      ...eip.hashStruct(primaryType, message),
    ]);

    final signed = types[primaryType]!.map((f) => f.name).toSet();
    final unsigned = message.keys.where((k) => !signed.contains(k)).toList();

    return VerifyResult(digest, _recover(digest, typed['signature']), unsigned);
  }

  List<int> hashStruct(String type, Map<String, dynamic> data) =>
      QuickCrypto.keccack256Hash(encodeData(type, data));

  List<int> encodeData(String type, Map<String, dynamic> data) {
    final out = <int>[...QuickCrypto.keccack256Hash(utf8.encode(encodeType(type)))];
    for (final f in types[type]!) {
      if (!data.containsKey(f.name)) {
        throw FormatException('$type.${f.name} is missing');
      }
      out.addAll(encodeValue(f.type, data[f.name], '$type.${f.name}'));
    }
    return out;
  }

  /// `Primary(type name,...)` followed by every referenced struct type,
  /// sorted by name.
  String encodeType(String primary) {
    final deps = <String>{};
    void collect(String t) {
      final base = _baseType(t);
      if (!types.containsKey(base) || deps.contains(base)) return;
      deps.add(base);
      for (final f in types[base]!) {
        collect(f.type);
      }
    }

    collect(primary);
    deps.remove(primary);
    return [primary, ...deps.toList()..sort()]
        .map((t) => '$t(${types[t]!.map((f) => '${f.type} ${f.name}').join(',')})')
        .join();
  }

  /// Encodes one value as 32 bytes.
  List<int> encodeValue(String type, Object? value, String path) {
    if (type.endsWith(']')) {
      final elemType = type.substring(0, type.lastIndexOf('['));
      if (value is! List) throw FormatException('$path must be an array');
      return QuickCrypto.keccack256Hash([
        for (var i = 0; i < value.length; i++) ...encodeValue(elemType, value[i], '$path[$i]'),
      ]);
    }
    if (types.containsKey(type)) return hashStruct(type, _map(value, path));
    if (type == 'string') {
      if (value is! String) throw FormatException('$path must be a string');
      return QuickCrypto.keccack256Hash(utf8.encode(value));
    }
    if (type == 'bytes') return QuickCrypto.keccack256Hash(_hex(value, path));
    if (type == 'bool') {
      if (value is! bool) throw FormatException('$path must be true or false');
      return _word(BigInt.from(value ? 1 : 0));
    }
    if (type == 'address') {
      final b = _hex(value, path);
      if (b.length != 20) throw FormatException('$path must be a 20-byte address');
      return [...List.filled(12, 0), ...b];
    }
    final bytesN = RegExp(r'^bytes(\d+)$').firstMatch(type);
    if (bytesN != null) {
      final n = int.parse(bytesN[1]!);
      final b = _hex(value, path);
      if (b.length != n) throw FormatException('$path must be $n bytes');
      return [...b, ...List.filled(32 - n, 0)];
    }
    final intN = RegExp(r'^(u?)int(\d*)$').firstMatch(type);
    if (intN != null) {
      final signed = intN[1]!.isEmpty;
      final bits = intN[2]!.isEmpty ? 256 : int.parse(intN[2]!);
      final v = _integer(value, path);
      final min = signed ? -(BigInt.one << (bits - 1)) : BigInt.zero;
      final max = signed ? (BigInt.one << (bits - 1)) - BigInt.one : (BigInt.one << bits) - BigInt.one;
      if (v < min || v > max) throw FormatException('$path is out of range for $type');
      return _word(v.isNegative ? (BigInt.one << 256) + v : v);
    }
    throw FormatException('$path has unsupported type "$type"');
  }

  /// Accepts a JSON integer or a string of decimal digits (optionally with a
  /// leading minus): EIP-712's JSON leaves the encoding open, and EAS tools
  /// write both forms.
  static BigInt _integer(Object? value, String path) {
    if (value is int) return BigInt.from(value);
    if (value is String && RegExp(r'^-?[0-9]+$').hasMatch(value)) return BigInt.parse(value);
    throw FormatException('$path must be an integer or a string of decimal digits, got ${jsonEncode(value)}');
  }

  static String _baseType(String t) => t.contains('[') ? t.substring(0, t.indexOf('[')) : t;

  static List<int> _word(BigInt v) {
    final hex = v.toRadixString(16).padLeft(64, '0');
    return BytesUtils.fromHexString(hex);
  }

  static List<int> _hex(Object? value, String path) {
    if (value is! String || !RegExp(r'^0x([0-9a-fA-F]{2})*$').hasMatch(value)) {
      throw FormatException('$path must be a 0x-prefixed hex string');
    }
    return BytesUtils.fromHexString(value.substring(2));
  }

  static Map<String, dynamic> _map(Object? value, String path) {
    if (value is! Map) throw FormatException('$path must be an object');
    return value.cast<String, dynamic>();
  }

  /// Recovers the signing address. Accepts EIP-712's 65-byte hex signature or
  /// the `{v, r, s}` object EAS uses.
  static String _recover(List<int> digest, Object? signature) {
    List<int> sig;
    if (signature is String) {
      sig = _hex(signature, 'signature');
      if (sig.length != 65) throw const FormatException('signature must be 65 bytes');
    } else if (signature is Map) {
      List<int> pad32(String k) {
        final b = _hex(signature[k], 'signature.$k');
        if (b.length > 32) throw FormatException('signature.$k is longer than 32 bytes');
        return [...List.filled(32 - b.length, 0), ...b];
      }

      final v = signature['v'];
      if (v is! int) throw const FormatException('signature.v must be an integer');
      sig = [...pad32('r'), ...pad32('s'), v];
    } else {
      throw const FormatException('signature is missing');
    }

    final pub = ETHVerifier.getPublicKey(digest, sig, hashMessage: false);
    if (pub == null) throw const FormatException('could not recover a public key from the signature');
    return EthAddrEncoder().encodeKey(pub.toBytes(EncodeType.uncompressed));
  }
}
