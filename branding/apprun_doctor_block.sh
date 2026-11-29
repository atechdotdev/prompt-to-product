# ------------------------------------------------------------ setup check
# `prompt2product --doctor [--json]` prints the setup check and exits
# (acadagent/doctor.py). It only reads, so it runs before the profile
# migration and starts no backend. python -I: the caller's PYTHON* variables
# and the user's site-packages cannot change what it runs.
if [ "${1:-}" = "--doctor" ]; then
    shift
    exec "$HERE/usr/bin/python" -I "$HERE/usr/Mod/AcadAgent/acadagent/doctor.py" "$@"
fi
