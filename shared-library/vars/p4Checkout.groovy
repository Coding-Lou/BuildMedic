// Syncs //game/main into a workspace that is unique per node and executor, and
// returns the changelist number. Pass pin: <change> to sync an exact changelist.
def call(Map args = [:]) {
    String pin = (args.pin ?: '').toString()
    String workspaceName = 'jenkins-${NODE_NAME}-${JOB_NAME}-${EXECUTOR_NUMBER}'

    def scmVars = checkout(
        // Pinned checkouts must not feed polling, or Jenkins would never see newer changes.
        poll: !pin,
        changelog: !pin,
        scm: perforce(
            credential: 'perforce-p4',
            // syncOnly keeps bin/obj between builds, so builds are incremental.
            populate: syncOnly(
                force: false, have: true, quiet: true, revert: true, pin: pin,
                parallel: [enable: false, path: '', threads: '0', minfiles: '0', minbytes: '0']),
            workspace: manualSpec(
                charset: 'none', cleanup: false, pinHost: false, name: workspaceName,
                spec: clientSpec(
                    allwrite: false, backup: false, changeView: '', clobber: true,
                    compress: false, line: 'LOCAL', locked: false, modtime: false,
                    rmdir: false, serverID: '', streamName: '', type: 'WRITABLE',
                    view: "//game/main/... //${workspaceName}/..."))))

    return pin ?: scmVars.P4_CHANGELIST
}
