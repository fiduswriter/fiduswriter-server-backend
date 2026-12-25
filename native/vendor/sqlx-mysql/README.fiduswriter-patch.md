Vendored copy of `sqlx-mysql` 0.8.6 (Apache-2.0/MIT, from crates.io).

Local Fidus Writer patch (see `[patch.crates-io]` in `native/Cargo.toml`):

- Adds `MySqlStream::is_unix_socket` (true when connected via
  `MySqlConnectOptions::socket`).
- In `connection/auth.rs::encrypt_rsa`, sends the cleartext password over Unix
  sockets as well as TLS (`if stream.is_tls || stream.is_unix_socket`).

Why: MySQL treats Unix socket connections as secure transport and expects a
cleartext password for `caching_sha2_password` full authentication. Stock
sqlx-mysql checks only `stream.is_tls` and sends an RSA-encrypted password
over the Unix socket, which MySQL rejects with `1045 (28000): Access denied`.
On TCP the RSA exchange still works, and `mysql_native_password` is unaffected.
