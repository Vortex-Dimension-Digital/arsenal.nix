{
  lib,
  stdenv,
  autoPatchelfHook,
  bison,
  cjson,
  cmake,
  cmakeFlags ? [ ],
  curl,
  doxygen,
  fetchFromGitHub,
  file,
  git,
  glib,
  gnutls,
  gpgme,
  gvm-libs,
  json-glib,
  krb5,
  libbsd,
  libclang,
  libgcrypt,
  libksba,
  libpcap,
  libsepol,
  libssh,
  libtasn1,
  makeWrapper,
  net-snmp,
  nmap,
  p11-kit,
  paho-mqtt-c,
  pandoc,
  pcre2,
  pkg-config,
  util-linux,
  # Feed scripts such as the Nmap port scanner wrapper run nmap from PATH.
  # Without it they do not run, and a scan needs another port scanner.
  withNmap ? true,
}:

let
  defaultCmakeFlags = [
    "-DCMAKE_BUILD_TYPE=Release"
    "-DCMAKE_INSTALL_PREFIX=/usr"
  ];
in
stdenv.mkDerivation (finalAttrs: {
  pname = "openvas-scanner";
  version = "23.54.0";

  src = fetchFromGitHub {
    owner = "greenbone";
    repo = "openvas-scanner";
    tag = "v${finalAttrs.version}";
    hash = "sha256-r67rGg54IgyCAybxe02YwBrAqYj3BDtkM86rlHWGIrQ=";
  };

  # Upstream builds with -Wextra -Werror. Current GCC flags comparisons of
  # `ip->ip_hl * 4` (at most 60) with size_t in nasl/nasl_packet_forgery.c.
  # Patching those lines broke whenever upstream changed that file, so only
  # this warning stays non-fatal; every other warning still fails the build.
  env.NIX_CFLAGS_COMPILE = "-Wno-error=sign-compare";

  nativeBuildInputs = [
    autoPatchelfHook
    bison
    cmake
    doxygen
    git
    makeWrapper
    pandoc
    pkg-config
  ];

  buildInputs = [
    cjson
    curl
    file
    glib
    gnutls
    gpgme
    gvm-libs
    json-glib
    krb5
    libbsd
    libclang
    libgcrypt
    libksba
    libpcap
    libsepol
    libssh
    libtasn1
    net-snmp
    p11-kit
    paho-mqtt-c
    pcre2
    util-linux
  ];

  # Consumer flags are appended so appliance builds can specialize runtime
  # paths with `.override { cmakeFlags = [ ... ]; }` without repeating these
  # package defaults.
  cmakeFlags = defaultCmakeFlags ++ cmakeFlags;

  installPhase = ''
    runHook preInstall

    DESTDIR="$out" cmake --install .

    mkdir -p "$out/bin"
    ln -s "$out/usr/sbin/openvas" "$out/bin/openvas"

    for program in openvas-nasl openvas-nasl-lint; do
      if [[ -x "$out/usr/bin/$program" ]]; then
        ln -s "$out/usr/bin/$program" "$out/bin/$program"
      fi
    done

    runHook postInstall
  '';

  postFixup = lib.optionalString withNmap ''
    wrapProgram "$out/usr/sbin/openvas" \
      --prefix PATH : ${lib.makeBinPath [ nmap ]}
  '';

  meta = {
    description = "Scanner component for Greenbone Community Edition";
    homepage = "https://github.com/greenbone/openvas-scanner";
    changelog = "https://github.com/greenbone/openvas-scanner/releases/tag/${finalAttrs.src.tag}";
    license = lib.licenses.gpl2Only;
    mainProgram = "openvas";
    platforms = lib.platforms.linux;
  };
})
