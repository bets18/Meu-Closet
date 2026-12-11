import { router } from 'expo-router';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao, Escolha } from '@/components/ui';
import { api, type Look, type Vocabulario } from '@/lib/api';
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
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => { api.vocabulario().then(setVocab).catch(() => {}); }, []);

  async function sugerir() {
    setPensando(true);
    setEditando(null);
    try {
      setLooks(await api.sugerirLooks({ pedido: pedido.trim() || undefined, ocasiao: ocasiao ?? undefined, clima: clima ?? undefined }));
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
            <Text style={st.rotulo}>Clima</Text>
            <Escolha opcoes={vocab.climas} valor={clima} onChange={setClima} />
          </>
        )}
        <Botao titulo={looks.length ? 'Sugerir outros 2' : 'Sugerir 2 looks'} carregando={pensando} onPress={sugerir} />
        {pensando && <Text style={st.sub}>A estilista está olhando o seu armário…</Text>}

        {looks.map((l, n) => (
          <View key={l.id} style={st.cartao}>
            <View style={st.cabeca}>
              <Text style={st.nome}>{l.nome ?? `Look ${n + 1}`}</Text>
              <Pressable hitSlop={10} onPress={() => setEditando(editando === l.id ? null : l.id)}
                style={[st.caneta, editando === l.id && { backgroundColor: cor.destaque }]}>
                <Text style={[st.canetaTexto, editando === l.id && { color: '#fff' }]}>{editando === l.id ? 'Pronto' : '✎'}</Text>
              </Pressable>
            </View>
            {!!l.dica && <Text style={st.sub}>{l.dica}</Text>}
            {editando === l.id && <Text style={st.sub}>Toque numa peça para trocar, no ✕ para tirar.</Text>}
            <LookEmpilhado pecas={l.pecas} editando={editando === l.id} aoTrocar={(ids) => trocar(l, ids)} />
            <Botao titulo="Aprovar este look" carregando={aprovando === l.id} desativado={aprovando !== null}
              onPress={() => aprovar(l)} />
          </View>
        ))}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  caixa: { minHeight: 64, borderWidth: 1, borderColor: cor.borda, borderRadius: 12, padding: 12, fontSize: 15, color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave },
  cartao: { gap: 10, padding: 12, borderRadius: 16, borderWidth: 1, borderColor: cor.borda, marginTop: 8 },
  cabeca: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  nome: { fontSize: 17, fontWeight: '700', color: cor.texto, flex: 1 },
  caneta: { minWidth: 36, height: 36, paddingHorizontal: 10, borderRadius: 18, backgroundColor: cor.fundoSuave,
    alignItems: 'center', justifyContent: 'center' },
  canetaTexto: { fontSize: 16, color: cor.destaque, fontWeight: '600' },
});
