import { router, Stack, useLocalSearchParams, useNavigation, usePreventRemove } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Botao, Chip, Escolha, FotoPeca } from '@/components/ui';
import { api, type Orcamento, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo, STATUS_TEXTO } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

const EDITAVEIS = ['tipo', 'cor_principal', 'cores_secundarias', 'estampa', 'tecido', 'caimento', 'comprimento',
  'estilos', 'ocasioes', 'climas', 'descricao_livre', 'regras_visuais', 'formalidade'] as const;
// campos que entram no pedido da foto IA
const MUDAM_A_FOTO = ['tipo', 'cor_principal', 'cores_secundarias', 'estampa', 'tecido', 'caimento', 'comprimento',
  'descricao_livre', 'regras_visuais'] as const;

export default function DetalhePeca() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [peca, setPeca] = useState<Peca | null>(null);
  const [rascunho, setRascunho] = useState<Partial<Peca>>({});
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [modoIA, setModoIA] = useState(true);
  const [ocupado, setOcupado] = useState(false);
  const [orcamento, setOrcamento] = useState<Orcamento | null>(null);
  const [erro, setErro] = useState('');
  const navigation = useNavigation();
  const bordas = useSafeAreaInsets();
  const mudou = Object.keys(rascunho).length > 0;

  // mudou a ficha e tocou em Voltar sem salvar: pergunta antes de perder as mudanças (heurística 5, prevenir erros)
  usePreventRemove(mudou && !ocupado, ({ data }) => {
    Alert.alert('Sair sem salvar?', 'Você mudou a ficha desta peça e ainda não salvou.', [
      { text: 'Continuar editando', style: 'cancel' },
      { text: 'Sair sem salvar', style: 'destructive', onPress: () => navigation.dispatch(data.action) },
    ]);
  });
  // No iOS o cabeçalho é translúcido e fica por cima do conteúdo: empurra a tela para baixo dele.
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => {
    api.peca(Number(id)).then(setPeca).catch((e) => setErro(e.message));
    api.vocabulario().then(setVocab).catch((e) => setErro(e.message));
    api.gastos().then((g) => setOrcamento(g.orcamento)).catch(() => {});
  }, [id]);

  if (!peca || !vocab) {
    return <Text style={{ padding: 24, paddingTop: 24 + topo, color: cor.textoSuave }}>{erro || 'Carregando…'}</Text>;
  }

  const v = { ...peca, ...rascunho };
  const set = (campo: keyof Peca) => (valor: any) => setRascunho((r) => ({ ...r, [campo]: valor }));

  async function executar(acao: () => Promise<Peca | unknown>, depois?: () => void) {
    setOcupado(true);
    try {
      if (mudou) {
        const mudancas = Object.fromEntries(Object.entries(rascunho).filter(([k]) => (EDITAVEIS as readonly string[]).includes(k)));
        setPeca(await api.editar(peca!.id, mudancas));
        setRascunho({});
        // mudou algo que aparece na imagem: oferece refazer a foto IA (custa, então pergunta antes)
        const mudouAparencia = Object.keys(mudancas).some((k) => (MUDAM_A_FOTO as readonly string[]).includes(k));
        if (mudouAparencia && peca!.foto_ia_status !== 'pendente') perguntarRefazer(true);
      }
      const r = await acao();
      if (r && typeof r === 'object' && 'id' in r) setPeca(r as Peca);
      depois?.();
    } catch (e: any) {
      Alert.alert('Não deu certo', e.message);
    } finally {
      setOcupado(false);
    }
  }

  function confirmarMesma(outra: number) {
    Alert.alert('É a mesma peça?', 'Esta aqui sai do armário (fica arquivada, não é apagada) e a outra continua.', [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Sim, é a mesma', onPress: () => executar(() => api.decidirSemelhanca(peca!.id, outra, 'mesma'), () => router.back()) },
    ]);
  }

  function perguntarRefazer(depoisDeSalvar: boolean) {
    Alert.alert(
      'Refazer a foto IA?',
      `${depoisDeSalvar ? 'Você mudou coisas que aparecem na imagem. ' : ''}A IA faz uma foto nova usando a ficha e suas observações. Isso gasta um pouco dos seus créditos do Gemini.`,
      [
        { text: 'Agora não', style: 'cancel' },
        {
          text: 'Refazer',
          onPress: () =>
            api.refazerFotoIA(peca!.id)
              .then(() => api.peca(peca!.id))
              .then(setPeca)
              .catch((e) => Alert.alert('Não deu certo', e.message)),
        },
      ],
    );
  }

  const tipos = Object.keys(vocab.tipo);
  // mesma regra do FotoPeca: mostra a foto IA quando ela está pronta
  const fotoNaTela: 'ia' | 'original' = modoIA && peca.foto_ia_status === 'pronta' && peca.foto_ia ? 'ia' : 'original';

  return (
    <>
      <Stack.Screen options={{ title: rotulo(v.tipo) }} />
      <ScrollView
        style={{ backgroundColor: cor.fundo }} // fundo branco: os chips cinza (não escolhidos) ficam visíveis
        contentInsetAdjustmentBehavior="never"
        automaticallyAdjustKeyboardInsets // o campo em que você digita sobe acima do teclado
        contentContainerStyle={{ padding: 16, paddingTop: 16 + topo, gap: 14, paddingBottom: mudou ? 140 : 60 }} keyboardShouldPersistTaps="handled">
        <FotoPeca peca={peca} modoIA={modoIA} estilo={{ width: '70%', alignSelf: 'center' }} />
        <View style={st.linha}>
          <Chip texto="Foto IA" ativo={modoIA} onPress={() => setModoIA(true)} />
          <Chip texto="Original" ativo={!modoIA} onPress={() => setModoIA(false)} />
          {(peca.foto_ia_status === 'erro' || peca.foto_ia_status === 'pronta') && (
            <Chip texto="Refazer foto IA" onPress={() => perguntarRefazer(false)} />
          )}
        </View>
        {/* pedido em lote: metade do preço, mas pode levar até 24 h; dá para pedir na hora pagando o preço cheio */}
        {peca.foto_ia_status === 'pendente' && !!peca.foto_ia_no_lote && !orcamento?.fotos_pecas_pausadas && (
          <>
            <Text style={st.status}>A foto IA foi no pedido em lote (metade do preço) e chega em até 24 h.</Text>
            <Botao titulo="Quero agora (preço cheio, US$ 0,07)" tipo="contorno" desativado={ocupado}
              onPress={() => executar(async () => {
                await api.fotoIAAgora(peca.id);
                return api.peca(peca.id);
              })} />
          </>
        )}
        {/* crédito do mês no fim: a foto IA desta peça espera o mês que vem, a não ser que ela fure a fila */}
        {peca.foto_ia_status === 'pendente' && orcamento?.fotos_pecas_pausadas && (
          orcamento.imagens_look_pausadas ? (
            <Text style={st.status}>Foto IA no mês que vem (crédito de imagens do mês acabou).</Text>
          ) : (
            <Botao titulo="Gerar foto IA agora mesmo assim (US$ 0,07)" tipo="contorno" desativado={ocupado}
              onPress={() => executar(async () => {
                await api.fotoIAAgora(peca.id);
                return api.peca(peca.id);
              })} />
          )
        )}
        {/* gira a foto que está na tela (IA ou original) — de graça, sem usar a IA */}
        <View style={st.linha}>
          <Chip texto="↺ Girar" onPress={() => !ocupado && executar(() => api.girar(peca.id, fotoNaTela, 'esquerda'))} />
          <Chip texto="Girar ↻" onPress={() => !ocupado && executar(() => api.girar(peca.id, fotoNaTela, 'direita'))} />
        </View>

        <Text style={st.status}>
          {STATUS_TEXTO[peca.status]}
          {peca.status === 'ativa' ? ` · usada ${peca.usos} ${peca.usos === 1 ? 'vez' : 'vezes'}` : ''}
        </Text>
        {!!peca.descricao_curta && <Text style={st.desc}>{peca.descricao_curta}</Text>}

        {(peca.semelhantes ?? []).length > 0 && (
          <View style={st.aviso}>
            <Text style={st.avisoTitulo}>Parece com {peca.semelhantes!.length === 1 ? 'outra peça' : 'outras peças'}:</Text>
            {peca.semelhantes!.map((s) => (
              <View key={s.id} style={st.semelhante}>
                <Pressable onPress={() => router.push(`/peca/${s.id}`)}>
                  <FotoPeca peca={s as unknown as Peca} modoIA semAviso estilo={{ width: 64 }} />
                </Pressable>
                <View style={{ flex: 1, gap: 6 }}>
                  <Text style={st.avisoTexto}>
                    {s.decisao === 'parecidas'
                      ? 'Você marcou como parecidas.'
                      : s.nivel === 'mesma'
                        ? 'A foto é quase igual: talvez seja a mesma peça cadastrada duas vezes.'
                        : `Mesmo tipo e mesma cor: ${s.descricao_curta ?? rotulo(s.tipo)}`}
                  </Text>
                  {s.decisao === null && (
                    <View style={st.linhaEsq}>
                      <Chip texto="É a mesma" onPress={() => !ocupado && confirmarMesma(s.id)} />
                      <Chip texto="Parecidas" onPress={() => !ocupado && executar(() => api.decidirSemelhanca(peca.id, s.id, 'parecidas'))} />
                      <Chip texto="Diferentes" onPress={() => !ocupado && executar(() => api.decidirSemelhanca(peca.id, s.id, 'diferentes'))} />
                    </View>
                  )}
                </View>
              </View>
            ))}
          </View>
        )}

        {peca.duvidas.length > 0 && peca.status === 'em_revisao' && (
          <View style={st.aviso}>
            <Text style={st.avisoTitulo}>A IA ficou em dúvida (confiança {rotulo(peca.confianca)}):</Text>
            {peca.duvidas.map((d) => <Text key={d} style={st.avisoTexto}>• {d}</Text>)}
          </View>
        )}

        <Campo nome="Tipo"><Escolha opcoes={tipos} valor={v.tipo} onChange={set('tipo')} /></Campo>
        <Campo nome="Cor principal"><Escolha opcoes={vocab.cor} valor={v.cor_principal} onChange={set('cor_principal')} /></Campo>
        <Campo nome="Outras cores"><Escolha multiplo opcoes={vocab.cor} valor={v.cores_secundarias} onChange={set('cores_secundarias')} /></Campo>
        <Campo nome="Comprimento (onde termina no seu corpo)">
          <Escolha opcoes={vocab.comprimento} valor={v.comprimento} onChange={set('comprimento')} />
        </Campo>
        <Campo nome="Caimento"><Escolha opcoes={vocab.caimento} valor={v.caimento} onChange={set('caimento')} /></Campo>
        <Campo nome="Tecido"><Escolha opcoes={vocab.tecido} valor={v.tecido} onChange={set('tecido')} /></Campo>
        <Campo nome="Estampa"><Escolha opcoes={vocab.estampa} valor={v.estampa} onChange={set('estampa')} /></Campo>
        <Campo nome="Estilo"><Escolha multiplo opcoes={vocab.estilos} valor={v.estilos} onChange={set('estilos')} /></Campo>
        <Campo nome="Ocasiões"><Escolha multiplo opcoes={vocab.ocasioes} valor={v.ocasioes} onChange={set('ocasioes')} /></Campo>
        <Campo nome="Clima"><Escolha multiplo opcoes={vocab.climas} valor={v.climas} onChange={set('climas')} /></Campo>
        <Campo nome="Formalidade (1 casual a 5 formal)">
          <Escolha opcoes={['1', '2', '3', '4', '5']} valor={v.formalidade ? String(v.formalidade) : null}
            onChange={(x: string) => set('formalidade')(Number(x))} />
        </Campo>
        <Campo nome="Regras para a imagem (uma por linha)">
          <TextInput
            style={st.campo}
            multiline
            value={(v.regras_visuais ?? []).join('\n')}
            onChangeText={(t) => set('regras_visuais')(t.split('\n'))}
            onEndEditing={() => set('regras_visuais')((v.regras_visuais ?? []).map((x) => x.trim()).filter(Boolean))}
            placeholder="ex.: a barra cobre o tornozelo"
          />
        </Campo>
        <Campo nome="Sua observação (o que a foto não mostra)">
          <TextInput style={st.campo} multiline value={v.descricao_livre ?? ''} onChangeText={set('descricao_livre')} />
        </Campo>

        <View style={{ gap: 8, marginTop: 8 }}>
          {peca.status === 'em_revisao' && !mudou && (
            <Botao titulo="Está certo: mandar para o armário"
              carregando={ocupado} onPress={() => executar(() => api.confirmar(peca.id), () => router.back())} />
          )}
          {peca.status === 'ativa' && (
            peca.usado_hoje ? (
              <Botao titulo="Usei hoje ✓ (tocar para desfazer)" tipo="texto" carregando={ocupado}
                onPress={() => executar(() => api.desfazerUsei(peca.id))} />
            ) : (
              <Botao titulo="Usei hoje" tipo="contorno" carregando={ocupado} onPress={() => executar(() => api.usei(peca.id))} />
            )
          )}
          {peca.status === 'arquivada' && (
            <Botao titulo="Voltar para o armário" carregando={ocupado}
              onPress={() => executar(() => api.restaurar(peca.id))} />
          )}
          {(peca.status === 'em_revisao' || peca.status === 'erro') && (
            <Botao titulo="Pedir para a IA ler de novo" tipo="texto"
              onPress={() => executar(() => api.tentarDeNovo(peca.id), () => router.back())} />
          )}
          {peca.status !== 'arquivada' && <Botao titulo="Arquivar peça" tipo="texto"
            onPress={() => Alert.alert('Arquivar?', 'Ela sai do armário e dos looks, mas não é apagada: dá para trazer de volta em Armário › Arquivadas.', [
              { text: 'Cancelar', style: 'cancel' },
              { text: 'Arquivar', style: 'destructive', onPress: () => executar(() => api.arquivar(peca.id), () => router.back()) },
            ])} />}
        </View>
      </ScrollView>
      {/* com mudança na ficha, o Salvar fica sempre à vista embaixo (não precisa rolar até o fim) */}
      {mudou && (
        <View style={[st.rodape, { paddingBottom: 12 + bordas.bottom }]}>
          {peca.status === 'em_revisao' ? (
            <Botao titulo="Salvar e mandar para o armário" carregando={ocupado}
              onPress={() => executar(() => api.confirmar(peca.id), () => router.back())} />
          ) : (
            <View style={{ flexDirection: 'row', gap: 8 }}>
              <Botao titulo="Desfazer" tipo="contorno" desativado={ocupado} onPress={() => setRascunho({})} />
              <Botao titulo="Salvar mudanças" carregando={ocupado} estilo={{ flex: 1 }} onPress={() => executar(async () => null)} />
            </View>
          )}
        </View>
      )}
    </>
  );
}

function Campo({ nome, children }: { nome: string; children: React.ReactNode }) {
  return (
    <View style={{ gap: 4 }}>
      <Text style={st.rotulo}>{nome}</Text>
      {children}
    </View>
  );
}

const st = StyleSheet.create({
  linha: { flexDirection: 'row', gap: 8, justifyContent: 'center' },
  linhaEsq: { flexDirection: 'row', gap: 6, flexWrap: 'wrap' },
  semelhante: { flexDirection: 'row', gap: 10, alignItems: 'center' },
  status: { color: cor.destaque, fontWeight: '600', textAlign: 'center' },
  desc: { color: cor.texto, fontSize: 15, textAlign: 'center' },
  aviso: { backgroundColor: '#FFF4E5', borderRadius: 10, padding: 12, gap: 4 },
  avisoTitulo: { fontWeight: '600', color: '#8A4B00' },
  avisoTexto: { color: '#8A4B00', fontSize: 13 },
  rotulo: { fontSize: 13, fontWeight: '600', color: cor.textoSuave },
  rodape: { position: 'absolute', left: 0, right: 0, bottom: 0, paddingHorizontal: 16, paddingTop: 12,
    backgroundColor: cor.fundo, borderTopWidth: 1, borderTopColor: cor.borda },
  campo: { borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 10, padding: 10, minHeight: 60, fontSize: 16, color: cor.texto },
});
