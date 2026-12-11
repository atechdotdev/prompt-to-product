# --------------------------------------------------------- host graphics libs
# The window is drawn by the SYSTEM's graphics driver (Mesa), which is loaded
# from the host and must get a libdrm at least as new as it was built for.
# Upstream bundles libdrm in usr/lib, where the launcher's RPATH finds it
# before the host's. MEASURED 2026-12-02 (Mesa 26.3.1, radeonsi, bundled libdrm
# 2.4.125): the driver fails to load with "undefined symbol:
# amdgpu_va_manager_query_sw_info" and the app aborts with "Could not
# initialize GLX" before any window opens.
#
# So the build moves the bundled libdrm to usr/lib/atech-fallback/
# (branding/host_graphics.py), and this block puts that folder on the search
# path only when the host has no libdrm.so.2 or an older one. With a newer
# host libdrm nothing is exported and every library gets the host's.
#
# ATECH_HOST_LIBDRM=<path> names the host library and skips the search; a path
# that does not exist forces the bundled copy (for support and for the tests).
atech_libdrm_minor() {  # .../libdrm.so.2 -> 134 for libdrm.so.2.134.0; "" if unknown
    local real base
    real="$(readlink -f "$1" 2>/dev/null)" || return 0
    [ -f "$real" ] || return 0
    base="${real##*/}"
    case "$base" in
        libdrm.so.2.*)
            base="${base#libdrm.so.2.}"; base="${base%%.*}"
            case "$base" in ''|*[!0-9]*) ;; *) printf '%s' "$base" ;; esac ;;
    esac
}
atech_host_libdrm() {  # the host's 64-bit libdrm.so.2, or nothing
    local tool line d
    if [ -n "${ATECH_HOST_LIBDRM+x}" ]; then
        printf '%s' "$ATECH_HOST_LIBDRM"; return 0
    fi
    for tool in /sbin/ldconfig /usr/sbin/ldconfig ldconfig; do
        command -v "$tool" >/dev/null 2>&1 || continue
        line="$("$tool" -p 2>/dev/null | grep -F 'libdrm.so.2 ' | grep -F 'x86-64' | head -n 1)"
        if [ -n "$line" ]; then printf '%s' "${line##* => }"; return 0; fi
        break
    done
    for d in /usr/lib/x86_64-linux-gnu /usr/lib64 /usr/lib /lib/x86_64-linux-gnu /lib64; do
        if [ -e "$d/libdrm.so.2" ]; then printf '%s' "$d/libdrm.so.2"; return 0; fi
    done
}
ATECH_FALLBACK_LIBS="$HERE/usr/lib/atech-fallback"
if [ -e "$ATECH_FALLBACK_LIBS/libdrm.so.2" ]; then
    _atech_own="$(atech_libdrm_minor "$ATECH_FALLBACK_LIBS/libdrm.so.2")"
    _atech_host="$(atech_libdrm_minor "$(atech_host_libdrm)")"
    if [ -z "$_atech_host" ] || [ -z "$_atech_own" ] || [ "$_atech_host" -lt "$_atech_own" ]; then
        # No host libdrm, an older one, or one we cannot date: as upstream
        # ships it, the bundled copy is used. Children the app starts drop
        # LD_LIBRARY_PATH again (acadagent/terminal.py, claude_cli.py).
        LD_LIBRARY_PATH="$ATECH_FALLBACK_LIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
        export LD_LIBRARY_PATH
    fi
    unset _atech_own _atech_host
fi
