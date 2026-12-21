const { spawnSync, spawn } = require('node:child_process')
const { existsSync } = require('node:fs')
const { join, resolve } = require('node:path')

const backendDir = resolve(__dirname, '..', 'backend')
const venvDir = join(backendDir, 'venv')
const isWin = process.platform === 'win32'
const venvPython = isWin
  ? join(venvDir, 'Scripts', 'python.exe')
  : join(venvDir, 'bin', 'python')

function findSystemPython() {
  const candidates = isWin ? ['python', 'py'] : ['python3', 'python']
  for (const cmd of candidates) {
    const result = spawnSync(cmd, ['--version'], { stdio: 'ignore' })
    if (result.status === 0) return cmd
  }
  return null
}

function runSyncOrExit(command, args) {
  const result = spawnSync(command, args, {
    cwd: backendDir,
    stdio: 'inherit',
  })
  if (result.error) {
    console.error(result.error.message)
    process.exit(1)
  }
  if (result.status !== 0) {
    process.exit(result.status ?? 1)
  }
}

const mode = process.argv[2]

if (mode === 'install') {
  if (!existsSync(venvPython)) {
    const systemPython = findSystemPython()
    if (!systemPython) {
      console.error('Python 3.10+ is required.')
      process.exit(1)
    }
    runSyncOrExit(systemPython, ['-m', 'venv', 'venv'])
  }

  runSyncOrExit(venvPython, ['-m', 'pip', 'install', '-r', 'requirements.txt'])
} else if (mode === 'dev') {
  if (!existsSync(venvPython)) {
    console.error('Backend virtual environment not found. Run "npm run install:backend" first.')
    process.exit(1)
  }

  const child = spawn(
    venvPython,
    ['-m', 'uvicorn', 'app.main:app', '--reload', '--port', '8000'],
    {
      cwd: backendDir,
      stdio: 'inherit',
    },
  )

  process.on('SIGINT', () => child.kill('SIGINT'))
  process.on('SIGTERM', () => child.kill('SIGTERM'))

  child.on('error', (error) => {
    console.error(error.message)
    process.exit(1)
  })
  child.on('exit', (code, signal) => {
    process.exit(code ?? (signal ? 1 : 0))
  })
} else {
  console.error('Usage: node scripts/chatbot.cjs <install|dev>')
  process.exit(1)
}
