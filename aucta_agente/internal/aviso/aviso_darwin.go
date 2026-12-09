//go:build darwin

package aviso

import (
	"fmt"
	"os/exec"
)

// A mensagem vai como argumento do script para não precisar escapar aspas do AppleScript.
const script = `on run argv
	display dialog (item 1 of argv) with title "Aucta Agente" buttons {"OK"} default button "OK" with icon ((item 2 of argv) as number)
end run`

const (
	iconeInformacao = "1"
	iconeErro       = "0"
)

func Mostrar(mensagem string, erro bool) {
	icone := iconeInformacao
	if erro {
		icone = iconeErro
	}
	if err := exec.Command("osascript", "-e", script, mensagem, icone).Run(); err != nil {
		fmt.Printf("\n%s\n\n", mensagem)
	}
}
