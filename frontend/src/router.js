import { createRouter, createWebHistory } from "vue-router";
import Layout from "@/layouts/Layout.vue";

const routes = [
	{
		path: "/",
		component: Layout,
		children: [
			{ path: "", name: "Cockpit", component: () => import("@/pages/Cockpit.vue"), meta: { titulo: "Cockpit" } },
			{
				path: "inconsistencias",
				name: "Inconsistencias",
				component: () => import("@/pages/Inconsistencias.vue"),
				meta: { titulo: "Inconsistências" },
			},
			{
				path: "cartao/:employee?",
				name: "Cartao",
				component: () => import("@/pages/CartaoPonto.vue"),
				meta: { titulo: "Cartão ponto" },
			},
			{
				path: "escalas",
				name: "Escalas",
				component: () => import("@/pages/Escalas.vue"),
				meta: { titulo: "Escalas" },
			},
			{
				// docs/PRD-quadro-tarefas.md: /ponto/minha-tarefa é a página sem login do colaborador
				path: "tarefas",
				name: "Tarefas",
				component: () => import("@/pages/Tarefas.vue"),
				meta: { titulo: "Tarefas", semFiltros: true },
			},
			{
				path: "termos",
				name: "Termos",
				component: () => import("@/pages/Termos.vue"),
				meta: { titulo: "Termos de ocorrências" },
			},
			{
				// docs/PRD-substituicoes.md: /ponto/talentos é a página sem login do QR Code
				path: "banco-talentos",
				name: "BancoTalentos",
				component: () => import("@/pages/BancoTalentos.vue"),
				meta: { titulo: "Banco de Talentos" },
			},
			{
				// RH, 16/12/2026: perfis RH, Gerente de unidade, Gerente geral e Sócio (só RH e administrador)
				path: "acessos",
				name: "Acessos",
				component: () => import("@/pages/Acessos.vue"),
				meta: { titulo: "Acessos", semFiltros: true },
			},
			{
				// docs/PRD-documentos-prontuario.md: só RH Ponto e System Manager
				path: "modelos-documento",
				name: "ModelosDocumento",
				component: () => import("@/pages/ModelosDocumento.vue"),
				meta: { titulo: "Modelos de documentos", semFiltros: true },
			},
			{
				path: "colaborador/:employee?",
				name: "Colaborador",
				component: () => import("@/pages/Colaborador.vue"),
				meta: { titulo: "Colaborador" },
			},
			{
				// docs/PRD-conferencia-folha-esocial.md: só RH Ponto e System Manager (o servidor recusa os outros)
				path: "conferencia-folha",
				name: "ConferenciaFolha",
				component: () => import("@/pages/ConferenciaFolha.vue"),
				meta: { titulo: "Conferência eSocial", semFiltros: true },
			},
			{
				// docs/prd_consignados_mensais_para_contabilidade.md: só RH Ponto e System Manager
				path: "consignados",
				name: "Consignados",
				component: () => import("@/pages/Consignados.vue"),
				meta: { titulo: "Consignados", semFiltros: true },
			},
		],
	},
	{ path: "/:caminho(.*)*", redirect: { name: "Cockpit" } },
];

const router = createRouter({
	history: createWebHistory("/ponto"),
	routes,
});

router.afterEach((to) => {
	document.title = to.meta.titulo ? `${to.meta.titulo} · Painel de ponto` : "Painel de ponto";
});

export default router;
