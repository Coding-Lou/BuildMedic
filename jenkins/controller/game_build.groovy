// Job DSL: the one pipeline job. Its Jenkinsfile is read from Perforce.
def ws = 'jenkins-${NODE_NAME}-${JOB_NAME}-jenkinsfile'

pipelineJob('game-build') {
    description('Builds //game/main. Triggered by polling Perforce for new changelists.')
    // Defined here, not in the Jenkinsfile: JCasC re-applies this script on every start,
    // which would silently drop a trigger registered by the pipeline until its next build.
    properties {
        pipelineTriggers {
            triggers {
                pollSCM {
                    scmpoll_spec('* * * * *')
                }
            }
        }
    }
    definition {
        cpsScm {
            scriptPath('Jenkinsfile')
            lightweight(true)
            scm {
                perforce {
                    credential('perforce-p4')
                    browser(null)
                    workspace {
                        manualSpec {
                            charset('none')
                            pinHost(false)
                            name(ws)
                            cleanup(false)
                            spec {
                                allwrite(false)
                                clobber(true)
                                compress(false)
                                locked(false)
                                modtime(false)
                                rmdir(false)
                                streamName('')
                                line('LOCAL')
                                view('//game/main/... //' + ws + '/...')
                                changeView('')
                                type('WRITABLE')
                                serverID('')
                                backup(false)
                            }
                        }
                    }
                    populate {
                        autoClean {
                            replace(true)
                            delete(true)
                            tidy(false)
                            modtime(false)
                            quiet(true)
                            pin('')
                            parallel {
                                enable(false)
                                path('')
                                threads('0')
                                minfiles('0')
                                minbytes('0')
                            }
                        }
                    }
                }
            }
        }
    }
}
