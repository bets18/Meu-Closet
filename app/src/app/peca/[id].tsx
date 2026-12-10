import { router, Stack, useLocalSearchParams } from 'expo-router';
import { useEffect, useState } from 'react';
import { Alert, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { Botao, Chip, Escolha, FotoPeca } from '@/components/ui';
import { api, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo, STATUS_TEXTO } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

const EDITAVEIS = ['tipo', 'cor_principal', 'cores_secundarias', 'estampa', 'tecido', 'caimento', 'comprimento',
  'estilos', 'ocasioes', 'climas', 'descricao_livre', 'regras_visuais', 'formalidade'] as const;

export default function DetalhePeca() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const [peca, setPeca] = useState<Peca | null>(null);
  const [rascunho, setRascunho] = useState<Partial<Peca>>({});
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [modoIA, setModoIA] = useState(true);
  const [ocupado, setOcupado] = useState(false);

  useEffect(() => {
    api.peca(Number(id)).then(setPeca);
    api.vocabulario().then(setVocab);
  }, [id]);

  if (!peca || !vocab) return <Text style={{ padding: 24, color: cor.textoSuave }}>Carregando…</Text>;

  const v = { ...peca, ...rascunho };
  const mudou = Object.keys(rascunho).length > 0;
  const set = (campo: keyof Peca) => (valor: any) => setRascunho((r) => ({ ...r, [campo]: valor }));

  async function executar(acao: () => Promise<Peca | unknown>, depois?: () => void) {
    setOcupado(true);
    try {
      if (mudou) {
        const mudancas = Object.fromEntries(Object.entries(rascunho).filter(([k]) => (EDITAVEIS as readonly string[]).includes(k)));
        setPeca(await api.editar(peca!.id, mudancas));
        setRascunho({});
      }
      const r = await acao();
      if (r && typeof r === 'object' && 'id' in r) setPeca(r as Peca);
      depois?.();
    } catch (e: any) {
      Alert.alert('Ops', e.message);
    } finally {
      setOcupado(false);
    }
  }

  const tipos = Object.keys(vocab.tipo);
  // os botões de girar viram a foto que está na tela
  const mostraIA = modoIA && peca.foto_ia_status === 'pronta';

  return (
    <>
      <Stack.Screen options={{ title: rotulo(v.tipo) }} />
      <ScrollView
        contentContainerStyle={{ padding: 16, gap: 14, paddingBottom: 60 }}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets // a caixa de texto sobe junto com o teclado
        keyboardDismissMode="interactive">
        <FotoPeca peca={peca} modoIA={modoIA} estilo={{ width: '70%', alignSelf: 'center' }} />
        <View style={st.linha}>
          <Chip texto="Foto IA" ativo={modoIA} onPress={() => setModoIA(true)} />
          <Chip texto="Original" ativo={!modoIA} onPress={() => setModoIA(false)} />
          <Chip texto="↺" onPress={() => executar(() => api.girar(peca.id, 270, mostraIA ? 'ia' : 'original'))} />
          <Chip texto="↻" onPress={() => executar(() => api.girar(peca.id, 90, mostraIA ? 'ia' : 'original'))} />
          {peca.foto_ia_status !== 'pendente' && (
            <Chip texto="Refazer foto IA" onPress={() => executar(() => api.refazerFotoIA(peca.id))} />
          )}
        </View>

        <Text style={st.status}>
          {STATUS_TEXTO[peca.status]}
          {peca.status === 'ativa' ? ` · usada ${peca.usos} ${peca.usos === 1 ? 'vez' : 'vezes'}` : ''}
        </Text>
        {!!peca.descricao_curta && <Text style={st.desc}>{peca.descricao_curta}</Text>}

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
          {peca.status === 'em_revisao' && (
            <Botao titulo={mudou ? 'Salvar e mandar para o armário' : 'Está certo: mandar para o armário'}
              carregando={ocupado} onPress={() => executar(() => api.confirmar(peca.id), () => router.back())} />
          )}
          {peca.status === 'ativa' && (
            <Botao titulo="Usei hoje" tipo="contorno" carregando={ocupado} onPress={() => executar(() => api.usei(peca.id))} />
          )}
          {mudou && peca.status !== 'em_revisao' && (
            <Botao titulo="Salvar mudanças" carregando={ocupado} onPress={() => executar(async () => null)} />
          )}
          {(peca.status === 'em_revisao' || peca.status === 'erro') && (
            <Botao titulo="Pedir para a IA ler de novo" tipo="texto"
              onPress={() => executar(() => api.tentarDeNovo(peca.id), () => router.back())} />
          )}
          <Botao titulo="Arquivar peça" tipo="texto"
            onPress={() => Alert.alert('Arquivar?', 'Ela sai do armário e dos looks, mas não é apagada.', [
              { text: 'Cancelar', style: 'cancel' },
              { text: 'Arquivar', style: 'destructive', onPress: () => executar(() => api.arquivar(peca.id), () => router.back()) },
            ])} />
        </View>
      </ScrollView>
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
  status: { color: cor.destaque, fontWeight: '600', textAlign: 'center' },
  desc: { color: cor.texto, fontSize: 15, textAlign: 'center' },
  aviso: { backgroundColor: '#FFF4E5', borderRadius: 10, padding: 12, gap: 4 },
  avisoTitulo: { fontWeight: '600', color: '#8A4B00' },
  avisoTexto: { color: '#8A4B00', fontSize: 13 },
  rotulo: { fontSize: 13, fontWeight: '600', color: cor.textoSuave },
  campo: { borderWidth: 1, borderColor: cor.borda, borderRadius: 10, padding: 10, minHeight: 60, fontSize: 14 },
});
