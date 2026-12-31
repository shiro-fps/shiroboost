# Shiro Boost

Aplicativo para Windows que reúne, em uma interface única, otimizações, manutenção e limpeza do sistema. Cada opção mostra o que faz, o nível de risco e, quando possível, como reverter.

> **Aviso importante:** o Shiro Boost altera configurações do Windows e precisa ser executado como administrador. Leia a descrição e o risco de cada opção antes de aplicar. Antes de usar opções com risco, crie um **ponto de restauração** (o botão fica sempre no topo do app). Use por sua conta e risco.

## Como é o app

| Otimizações | Limpeza |
|---|---|
| ![Página Otimizações do Shiro Boost](docs/otimizacoes.png) | ![Página Limpeza do Shiro Boost](docs/limpeza.png) |
| **Drivers** | **Programas** |
| ![Página Drivers do Shiro Boost](docs/drivers.png) | ![Página Programas do Shiro Boost](docs/programas.png) |

## O que o app faz

- **Painel**: visão geral do sistema, saúde dos discos (vida útil restante), estado das otimizações e resultados medidos (espaço liberado, apps removidos e demais registros reais do uso do app). Avisos aparecem quando um disco está quase cheio ou quando a saúde de um disco piora desde a última abertura.
- **Busca global**: campo no topo para achar qualquer página, ajuste ou tarefa digitando parte do nome.
- **Otimizações**: mais de 30 ajustes do Windows, com filtros por categoria. O estado de cada ajuste é lido do Windows, então o app mostra o que já está aplicado. Cada ajuste pode ser revertido.
- **Limpeza**: área própria com o tamanho encontrado em cada item (medido sem apagar nada), seleção por categoria e histórico das limpezas realizadas, com o espaço liberado em cada uma.
- **Debloat**: remoção manual de apps pré-instalados de uma lista curta e conhecida, separados em "Seguro remover" e "Opcional". Nada vem marcado, a remoção vale só para o usuário atual e os apps removidos ficam registrados, com atalho para reinstalar pela Microsoft Store.
- **Bugs e sugestões**: formulário no app que abre a página oficial de relatos já preenchida, para revisão e envio manual no navegador. Nada é enviado automaticamente.
- **Drivers**: inventário dos drivers instalados com versão e data, destaque para os mais antigos das classes importantes e atalhos oficiais de atualização (Windows Update e página do fabricante). Nenhum driver é baixado ou instalado pelo app.
- **Otimizar apps**: detecção de apps conhecidos (Discord, Steam, Spotify, navegadores, OBS, VS Code) com limpeza de cache medida e, onde há configuração documentada, ajuste de aceleração de hardware com backup e desfazer.
- **Diagnóstico**: leitura de processador, memória, disco do sistema e itens de inicialização, com achados explicados em linguagem simples e atalho para a página relacionada. Sem promessa de ganho de FPS: é uma leitura do estado atual, não um benchmark.
- **Arquivos grandes**: varredura de arquivos grandes e de possíveis duplicados (confirmados por conteúdo) para revisão manual, com atalho para abrir a pasta de cada um. Pastas do sistema ficam fora da varredura e **nada é apagado pelo app** nessa página.
- **Manutenção**: reparo do sistema, antivírus, disco, memória, rede e atualizações.
- **Inicialização**: liga e desliga os programas e tarefas que abrem junto com o Windows. Programas também podem ser removidos da inicialização (só a entrada é apagada, o programa continua instalado) e restaurados depois na seção Removidos.
- **Restauração**: cria e lista pontos de restauração.
- **Programas**: instalação e atualização de programas por categoria (via winget).
- **Ferramentas**: saúde dos discos, histórico de execuções, liberar RAM, reiniciar o Explorer e manutenção automática agendada.
- **Relatório e logs**: relatório de cada execução e histórico.
- **Configurações**: preferências do próprio app, verificação de atualizações e exportação/importação das configurações (perfis e registros) em um arquivo único, com backup automático antes de importar.
- **O que mudou**: depois de atualizar, a primeira abertura mostra um resumo das novidades da versão.

## Regras de segurança do projeto

- Nunca desativa antivírus, firewall ou o Windows Update de forma permanente.
- Não desativa a Integridade da Memória como "otimização".
- Não remove aplicativos nativos do Windows em massa: no Debloat, cada app é selecionado e confirmado individualmente, só do usuário atual, e loja, navegador, segurança e componentes do sistema nunca entram na lista.
- A limpeza só age em locais permitidos e nunca apaga Downloads, `Windows.old`, drivers ou idiomas.
- Faz backup do registro antes de alterar e guarda o valor anterior para reverter.
- Nenhum ajuste nem tarefa de manutenção vem marcado ao abrir o app, e o app **não reinicia o PC**: apenas recomenda quando for útil.

## Atualização pelo app

O Shiro Boost verifica discretamente, ao abrir, se há uma versão mais nova nas Releases deste repositório — também é possível verificar manualmente em Configurações. Havendo versão nova, o botão **Baixar e instalar** baixa o instalador oficial, confere o tamanho e a integridade (SHA-256) do arquivo e só então abre o instalador para confirmação. Nada é instalado sem confirmação.

## Requisitos

- Windows 10 ou 11, 64 bits (alguns ajustes só existem no Windows 11). O desenvolvimento e o uso principal são no Windows 11.
- Direitos de administrador.

## Instalação

Baixe o `ShiroBoost_Setup.exe` mais recente na página de **[Releases](../../releases)** e execute. Não é preciso instalar Python nem outras dependências.

> O instalador não é assinado digitalmente, então o Windows pode exibir o aviso de "editor desconhecido". O projeto é gratuito e todo o código-fonte está neste repositório, disponível para conferência e inspeção de qualquer pessoa. Baixe sempre pela página oficial de Releases deste repositório.

## Gerar a partir do código

Pré-requisitos na máquina de quem gera: Python 3, `PySide6` e `PyInstaller`. O [Inno Setup](https://jrsoftware.org/isinfo.php) é opcional e só é necessário para gerar o instalador.

1. Clone ou baixe este repositório.
2. Execute `GERAR_PROGRAMA.bat`.
3. As saídas ficam em `dist\ShiroBoost\ShiroBoost.exe` e, com o Inno Setup instalado, em `Output\ShiroBoost_Setup.exe`.

## Estrutura

```
app/
  shiro_app.py   interface (PySide6/Qt)
  motor.py       lógica: ajustes, manutenção, detecção de estados, relatórios
launcher.py      lançador que carrega os arquivos da pasta app
installer.iss    script do instalador (Inno Setup)
GERAR_PROGRAMA.bat
shiro_boost.ico / shiro_boost.png
```

Os arquivos da pasta `app` são lidos de fora do executável. Instalado em `Program Files`, só um administrador consegue alterá-los.

## Relatar um problema

Abra uma *issue* informando a versão do app (aparece no menu lateral), a versão do Windows e o que aconteceu. Os logs ficam em `%LOCALAPPDATA%\ShiroBoost\logs`. **Antes de anexar um log, revise o conteúdo**: ele pode conter o seu nome de usuário do Windows e caminhos de pastas.

## Versão oficial e direitos

Este repositório é a **única fonte oficial** do Shiro Boost. Downloads e atualizações oficiais são publicados somente na página de [Releases](../../releases) deste repositório; cópias encontradas em outros lugares não são oficiais.

© 2026 Daniel Melo (shiro-fps). Todos os direitos reservados. O código está disponível para consulta, mas cópia, modificação ou redistribuição não são autorizadas sem permissão do autor.

## Contribuidores

- **Daniel Melo** — criador e mantenedor do Shiro Boost.
- **Claude** (Anthropic) — inteligência artificial que auxiliou na programação e na revisão.
- **Muse** (Meta) — inteligência artificial que auxiliou na programação, na revisão e na documentação.

## Créditos e marcas

Interface feita com [PySide6](https://doc.qt.io/qtforpython-6/) (Qt for Python), empacotada com [PyInstaller](https://pyinstaller.org/) e instalador feito com [Inno Setup](https://jrsoftware.org/isinfo.php). Windows, Xbox e outros nomes citados pertencem aos seus respectivos donos; este projeto não é afiliado nem endossado por eles.
