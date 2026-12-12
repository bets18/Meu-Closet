import { router, useLocalSearchParams } from 'expo-router';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao, Escolha } from '@/components/ui';
import { api, type Look, type Peca, type Vocabulario } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

// Pedir look: a IA mostra 2 opções montadas com as peças (sem gastar imagem).
// Você aprova uma (aí sim gera a imagem no manequim) ou toca na canetinha para trocar peças.
export default function NovoLook() {
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [pedido, setPedido] = useState('');
  const [ocasiao, setOcasiao] = useState<string | null>(null);
  const [clima, setClima] = useState<string | null>(null);
  const [looks, setLooks] = useState<Look[]>([]);
  const [editando, setEditando] = useState<number | null>(null);
  const [pensando, setPensando] = useState(false);
  const [aprovando, setAprovando] = useState<number | null>(null);
  const [fixas, setFixas] = useState<Peca[]>([]);
  const { escolher } = useLocalSearchParams<{ escolher?: string }>();
  const [escolhidas, setEscolhidas] = useState<Peca[]>([]);
  const [armario, setArmario] = useState<Peca[]>([]);
  const [editandoFixas, setEditandoFixas] = useState(false);
  const [motivo, setMotivo] = useState<{ id: number; texto: string } | null>(null);
  const [regras, setRegras] = useState(0);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => {
    api.vocabulario().then(setVocab).catch(() => {});
    api.preferencias().then((p) => setRegras(p.length)).catch(() => {});
    if (escolher) api.listar().then(setArmario).catch(() => {});
  }, [escolher]);

  function trocarEscolhidas(ids: number[]) {
    const por = new Map([...armario, ...escolhidas].map((p) => [p.id, p]));
    setEscolhidas(ids.map((i) => por.get(i)).filter((p): p is Peca => !!p));
  }

  // peças de sempre da ocasião escolhida (ex.: bolsa e tênis da faculdade)
  useEffect(() => {
    let vivo = true;
    (ocasiao ? api.fixas(ocasiao) : Promise.resolve([])).then((f) => vivo && setFixas(f)).catch(() => {});
    return () => { vivo = false; };
  }, [ocasiao]);

  async function trocarFixas(ids: number[]) {
    if (!ocasiao) return;
    try {
      setFixas(await api.trocarFixas(ocasiao, ids));
    } catch (e: any) {
      Alert.alert('Não deu para salvar', e.message);
    }
  }

  async function naoGostei(look: Look, texto: string) {
    try {
      await api.naoGostei(look.id, texto);
      setLooks((ls) => ls.filter((l) => l.id !== look.id));
      if (texto.trim()) setRegras((n) => n + 1);
      setMotivo(null);
    } catch (e: any) {
      Alert.alert('Não deu para salvar', e.message);
    }
  }

  async function sugerir() {
    setPensando(true);
    setEditando(null);
    try {
      setLooks(await api.sugerirLooks({
        pedido: pedido.trim() || undefined, ocasiao: ocasiao ?? undefined, clima: clima ?? undefined,
        pecas_escolhidas: escolhidas.length ? escolhidas.map((p) => p.id) : undefined,
      }));
    } catch (e: any) {
      Alert.alert('Não deu para montar', e.message);
    } finally {
      setPensando(false);
    }
  }

  async function trocar(look: Look, ids: number[]) {
    try {
      const novo = await api.trocarPecasLook(look.id, ids);
      setLooks((ls) => ls.map((l) => (l.id === look.id ? novo : l)));
    } catch (e: any) {
      Alert.alert('Não deu para trocar', e.message);
    }
  }

  async function aprovar(look: Look) {
    setAprovando(look.id);
    try {
      await api.aprovarLook(look.id);
      // a outra sugestão não vai para os guardados
      await Promise.all(looks.filter((l) => l.id !== look.id).map((l) => api.descartarLook(l.id).catch(() => {})));
      router.replace(`/look/${look.id}`);
    } catch (e: any) {
      Alert.alert('Não deu para aprovar', e.message);
      setAprovando(null);
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
        keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
        {!!escolher && (
          <View style={st.fixas}>
            <Text style={st.rotulo}>Peças que você quer usar</Text>
            <Text style={st.sub}>Escolha uma ou mais; a estilista monta os 2 looks em volta delas.</Text>
            <LookEmpilhado pecas={escolhidas} editando aoTrocar={trocarEscolhidas} largura={90} />
          </View>
        )}
        <Text style={st.rotulo}>Pra onde você vai? (opcional)</Text>
        <TextInput
          style={st.caixa}
          value={pedido}
          onChangeText={setPedido}
          placeholder="ex.: jantar sexta, quero algo elegante mas confortável"
          placeholderTextColor={cor.textoSuave}
          multiline
        />
        {vocab && (
          <>
            <Text style={st.rotulo}>Ocasião</Text>
            <Escolha opcoes={vocab.ocasioes} valor={ocasiao} onChange={setOcasiao} />
            {ocasiao && (
              <View style={st.fixas}>
                <View style={st.cabeca}>
                  <Text style={[st.rotulo, { flex: 1 }]}>
                    {fixas.length ? `Peças de sempre (${rotulo(ocasiao)}):` : `Tem peça que você sempre usa (${rotulo(ocasiao)})? Toque no ✎`}
                  </Text>
                  <Pressable hitSlop={10} onPress={() => setEditandoFixas(!editandoFixas)} role="button"
                    aria-label={editandoFixas ? 'Terminar de editar peças de sempre' : 'Editar peças de sempre'}
                    style={[st.caneta, editandoFixas && { backgroundColor: cor.destaque }]}>
                    <Text style={[st.canetaTexto, editandoFixas && { color: '#fff' }]}>{editandoFixas ? 'Pronto' : '✎'}</Text>
                  </Pressable>
                </View>
                {(fixas.length > 0 || editandoFixas) && (
                  <LookEmpilhado pecas={fixas} editando={editandoFixas} aoTrocar={trocarFixas} largura={80} />
                )}
              </View>
            )}
            <Text style={st.rotulo}>Clima</Text>
            <Escolha opcoes={vocab.climas} valor={clima} onChange={setClima} />
          </>
        )}
        <Botao titulo={looks.length ? 'Sugerir outros 2' : 'Sugerir 2 looks'} carregando={pensando} onPress={sugerir} />
        {pensando && <Text style={st.sub}>A estilista está olhando o seu armário…</Text>}
        <Pressable onPress={() => router.push('/regras')} role="link">
          <Text style={st.link}>Suas regras para a estilista ({regras}) ›</Text>
        </Pressable>

        {looks.map((l, n) => (
          <View key={l.id} style={st.cartao}>
            <View style={st.cabeca}>
              <Text style={st.nome}>{l.nome ?? `Look ${n + 1}`}</Text>
              <Pressable hitSlop={10} onPress={() => setEditando(editando === l.id ? null : l.id)} role="button"
                aria-label={editando === l.id ? 'Terminar de trocar peças' : 'Trocar peças deste look'}
                style={[st.caneta, editando === l.id && { backgroundColor: cor.destaque }]}>
                <Text style={[st.canetaTexto, editando === l.id && { color: '#fff' }]}>{editando === l.id ? 'Pronto' : '✎'}</Text>
              </Pressable>
            </View>
            {!!l.dica && <Text style={st.sub}>{l.dica}</Text>}
            {editando === l.id && <Text style={st.sub}>Toque numa peça para trocar, no ✕ para tirar.</Text>}
            <LookEmpilhado pecas={l.pecas} editando={editando === l.id} aoTrocar={(ids) => trocar(l, ids)} />
            <Botao titulo="Aprovar este look" carregando={aprovando === l.id} desativado={aprovando !== null}
              onPress={() => aprovar(l)} />
            {motivo?.id === l.id ? (
              <View style={{ gap: 8 }}>
                <TextInput
                  style={st.caixa}
                  value={motivo.texto}
                  onChangeText={(texto) => setMotivo({ id: l.id, texto })}
                  placeholder="O que não combinou? ex.: vestido não é pra faculdade; esse top tem muito decote"
                  placeholderTextColor={cor.textoSuave}
                  multiline
                  autoFocus
                />
                <Text style={st.sub}>Vira uma regra: a estilista não repete isso.</Text>
                <Botao titulo="Descartar e lembrar" tipo="contorno" onPress={() => naoGostei(l, motivo.texto)} />
              </View>
            ) : (
              <Botao titulo="Não gostei" tipo="texto" onPress={() => setMotivo({ id: l.id, texto: '' })} />
            )}
          </View>
        ))}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  caixa: { minHeight: 64, borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 12, padding: 12, fontSize: 16, color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave },
  cartao: { gap: 10, padding: 12, borderRadius: 16, borderWidth: 1, borderColor: cor.borda, marginTop: 8 },
  cabeca: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  nome: { fontSize: 17, fontWeight: '700', color: cor.texto, flex: 1 },
  caneta: { minWidth: 36, height: 36, paddingHorizontal: 10, borderRadius: 18, backgroundColor: cor.fundoSuave,
    alignItems: 'center', justifyContent: 'center' },
  fixas: { gap: 8, padding: 12, borderRadius: 14, borderWidth: 1, borderColor: cor.borda },
  link: { fontSize: 14, color: cor.destaque, textAlign: 'center', paddingVertical: 4 },
  canetaTexto: { fontSize: 16, color: cor.destaque, fontWeight: '600' },
});
