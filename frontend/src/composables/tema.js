// Tema do painel: "auto" segue o sistema; "claro"/"escuro" fixam (guardado neste navegador)
import { ref } from "vue";

const CHAVE = "ponto-tema";
export const TEMAS = [
	{ valor: "auto", rotulo: "Automático" },
	{ valor: "claro", rotulo: "Claro" },
	{ valor: "escuro", rotulo: "Escuro" },
];

function lido() {
	try {
		const v = localStorage.getItem(CHAVE);
		return TEMAS.some((t) => t.valor === v) ? v : "auto";
	} catch {
		return "auto";
	}
}

export const tema = ref(lido());

export function aplicarTema(valor = tema.value) {
	tema.value = valor;
	const raiz = document.documentElement;
	if (valor === "auto") raiz.removeAttribute("data-tema");
	else raiz.setAttribute("data-tema", valor);
	try {
		localStorage.setItem(CHAVE, valor);
	} catch {
		// navegador sem armazenamento: vale só nesta aba
	}
}
