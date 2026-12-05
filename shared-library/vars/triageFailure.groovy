// Runs the AI triage script after a failed build. It is strictly read-only and
// must never change the pipeline result: every error is caught and logged.
def call(Map args = [:]) {
    try {
        // Read before node() so the tail shows the failure, not the triage setup.
        // Fetch extra lines: the script drops plugin noise and keeps the last 200.
        String log = consoleTail(500)
        String change = (args.change ?: '').toString()
        String lastGood = currentBuild.previousSuccessfulBuild?.buildVariables?.BUILD_CHANGE ?: ''

        timeout(time: 6, unit: 'MINUTES') {
            node('dotnet') {
                dir('triage') {
                    deleteDir()
                    writeFile file: 'console.log', text: log
                    writeFile file: 'triage.py', text: libraryResource('buildmedic/triage.py')
                    try {
                        unstash 'test-results'
                    } catch (ignored) {
                        echo 'No test results to analyse (the build failed before the tests).'
                    }
                    withCredentials([
                        usernamePassword(credentialsId: 'perforce-userpass',
                                         usernameVariable: 'P4USER', passwordVariable: 'TRIAGE_P4_PASSWORD'),
                        string(credentialsId: 'anthropic-api-key', variable: 'ANTHROPIC_API_KEY')
                    ]) {
                        withEnv(["P4PORT=p4d:1666", "TRIAGE_CHANGE=${change}", "TRIAGE_LAST_GOOD=${lastGood}"]) {
                            sh '/opt/triage-venv/bin/python triage.py --console console.log --results artifacts/test-results'
                        }
                    }
                    archiveArtifacts artifacts: 'triage.md, triage.json'
                    currentBuild.description = readFile('description.txt')
                    deleteDir()
                }
            }
        }
    } catch (err) {
        echo "AI triage skipped, build result unchanged: ${err}"
    }
}

// Needs the trusted (global) library: rawBuild is not available in the sandbox.
@NonCPS
private String consoleTail(int lines) {
    return currentBuild.rawBuild.getLog(lines).join('\n')
}
