import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:shower_booking/features/auth/data/auth_repository.dart';
import 'package:shower_booking/features/auth/data/token_store.dart';

class _ResponseAdapter implements HttpClientAdapter {
  _ResponseAdapter(this.responseBody);

  final String responseBody;
  RequestOptions? requestOptions;

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requestOptions = options;
    return ResponseBody.fromString(
      responseBody,
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

class _TokenStore implements TokenStore {
  String? accessToken;
  String? refreshToken;

  @override
  Future<void> clearTokens() async {
    accessToken = null;
    refreshToken = null;
  }

  @override
  Future<String?> readAccessToken() async => accessToken;

  @override
  Future<String?> readRefreshToken() async => refreshToken;

  @override
  Future<void> saveTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    this.accessToken = accessToken;
    this.refreshToken = refreshToken;
  }
}

void main() {
  late Dio dio;
  late _ResponseAdapter adapter;
  late _TokenStore tokenStore;
  late AuthRepository repository;

  void setUpRepository(String responseBody) {
    dio = Dio(BaseOptions(baseUrl: 'https://example.test/api/'));
    adapter = _ResponseAdapter(responseBody);
    dio.httpClientAdapter = adapter;
    tokenStore = _TokenStore();
    repository = AuthRepository(dio, tokenStore);
  }

  test('logs in and stores both returned tokens', () async {
    setUpRepository('{"access":"access-token","refresh":"refresh-token"}');

    final tokens = await repository.login(
      username: 'test-user',
      password: 'test-password',
    );

    expect(adapter.requestOptions!.uri.path, '/api/auth/token/');
    expect(adapter.requestOptions!.data, {
      'username': 'test-user',
      'password': 'test-password',
    });
    expect(tokens.access, 'access-token');
    expect(tokenStore.accessToken, 'access-token');
    expect(tokenStore.refreshToken, 'refresh-token');
  });

  test('registers and stores both returned tokens', () async {
    setUpRepository('{"access":"access-token","refresh":"refresh-token"}');

    await repository.register(
      username: 'new-user',
      email: 'new-user@example.test',
      password: 'strong-password',
    );

    expect(adapter.requestOptions!.uri.path, '/api/auth/register/');
    expect(adapter.requestOptions!.data, {
      'username': 'new-user',
      'email': 'new-user@example.test',
      'password': 'strong-password',
    });
    expect(tokenStore.accessToken, 'access-token');
    expect(tokenStore.refreshToken, 'refresh-token');
  });

  test('rejects malformed token responses without storing tokens', () async {
    setUpRepository('{"access":"","refresh":"refresh-token"}');

    await expectLater(
      repository.login(username: 'test-user', password: 'test-password'),
      throwsA(isA<FormatException>()),
    );

    expect(tokenStore.accessToken, isNull);
    expect(tokenStore.refreshToken, isNull);
  });
}
