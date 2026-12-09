# -------------------------------------------------------------- window system
# Upstream's launcher forces X11 (its QT_QPA_PLATFORM=xcb line above), also in
# a Wayland session, where the app then runs through XWayland. A compositor
# that scales XWayland windows itself draws such a window at 1x and stretches
# it. MEASURED 2026-12-09 (Hyprland, a 2560x1600 panel at scale 1.33): the
# whole window is blurry on X11; the same tree started natively on Wayland is
# sharp (the window's pixel ratio is the output's) and the 3D view shows the
# same picture.
#
#   ATECH_WINDOW_SYSTEM=wayland   run natively on Wayland
#   ATECH_WINDOW_SYSTEM=x11       upstream's choice; the default
#
# X11 stays the default: only the start, Home, opening a project and the 3D
# view were looked at on Wayland, on one compositor. `wayland` is taken only
# in a Wayland session and when this image has Qt's Wayland backend;
# otherwise the app starts on X11 and says so.
#
# XKB_CONFIG_ROOT: the bundled libxkbcommon looks for its keyboard tables in
# the build machine's folder, finds none, and Qt's Wayland backend then
# crashes on the first keymap (MEASURED: SIGSEGV in
# xkb_keymap_new_from_buffer, before any window). The system's tables are
# named first - a child program gets the path it would use anyway - and the
# bundled ones only when the system has none. A value the caller set is kept.
ATECH_XKB_DIRS="${ATECH_XKB_DIRS:-/usr/share/X11/xkb:/usr/share/xkeyboard-config-2:$HERE/usr/share/X11/xkb}"
case "${ATECH_WINDOW_SYSTEM:-x11}" in
    wayland)
        if [ -z "${WAYLAND_DISPLAY:-}" ]; then
            echo "[atech] ATECH_WINDOW_SYSTEM=wayland, but this is not a Wayland session (WAYLAND_DISPLAY is not set); starting on X11" >&2
        elif ! ls "$HERE"/usr/lib/qt6/plugins/platforms/libqwayland-*.so >/dev/null 2>&1; then
            echo "[atech] ATECH_WINDOW_SYSTEM=wayland, but this build has no Wayland backend; starting on X11" >&2
        else
            export QT_QPA_PLATFORM=wayland
            if [ -z "${XKB_CONFIG_ROOT:-}" ]; then
                _atech_ifs="$IFS"; IFS=":"
                for _atech_d in $ATECH_XKB_DIRS; do
                    if [ -d "$_atech_d/rules" ]; then
                        export XKB_CONFIG_ROOT="$_atech_d"
                        break
                    fi
                done
                IFS="$_atech_ifs"
                unset _atech_ifs _atech_d
            fi
        fi
        ;;
    x11|"")
        ;;
    *)
        echo "[atech] ATECH_WINDOW_SYSTEM=${ATECH_WINDOW_SYSTEM}: not one of x11, wayland; starting on X11" >&2
        ;;
esac
unset ATECH_XKB_DIRS
