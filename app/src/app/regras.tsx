import { useHeaderHeight } from 'expo-router/react-navigation';
import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { Botao, Escolha } from '@/components/ui';
import { api, type Preferencia, type Vocabulario } from '@/lib/api';
import { rotulo } from '@/lib/rotulos';
import { cor } from '@/lib/tema';

const FORCAS = { nunca: 'Nunca', evitar: 'Evitar', prefiro: 'Prefiro' } as const;

// O que a estilista precisa saber de você ("na faculdade, nada de decote"). Vale para todo look.
export default function Regras() {
  const [regras, setRegras] = useState<Preferencia[]>([]);
  const [vocab, setVocab] = useState<Vocabulario | null>(null);
  const [texto, setTexto] = useState('');
  const [forca, setForca] = useState<keyof typeof FORCAS>('evitar');
  const [quando, setQuando] = useState<string | null>(null);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => {
    api.preferencias().then(setRegras).catch(() => {});
    api.vocabulario().then(setVocab).catch(() => {});
  }, []);

  async function adicionar() {
    try {
      const nova = await api.criarPreferencia({ texto, forca, contexto: quando });
      setRegras((r) => [nova, ...r]);
      setTexto('');
      setQuando(null);
    } catch (e: any) {
      Alert.alert('Não deu para salvar', e.message);
    }
  }

  function apagar(r: Preferencia) {
    Alert.alert('Apagar esta regra?', r.texto, [
      { text: 'Cancelar', style: 'cancel' },
      { text: 'Apagar', style: 'destructive', onPress: () =>
        api.apagarPreferencia(r.id).then(() => setRegras((rs) => rs.filter((x) => x.id !== r.id))) },
    ]);
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
        keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
        <Text style={st.sub}>A estilista segue estas regras em todo look. Os “Não gostei” também aparecem aqui.</Text>
        <TextInput style={st.caixa} value={texto} onChangeText={setTexto} multiline
          placeholder="ex.: decote grande; vestido longo; salto" placeholderTextColor={cor.textoSuave} />
        <Text style={st.rotulo}>Força da regra</Text>
        <Escolha opcoes={Object.keys(FORCAS)} valor={forca} onChange={(v) => setForca(v ?? 'evitar')} />
        {vocab && (
          <>
            <Text style={st.rotulo}>Só em (opcional)</Text>
            <Escolha opcoes={vocab.ocasioes} valor={quando} onChange={setQuando} />
          </>
        )}
        <Botao titulo="Adicionar regra" desativado={!texto.trim()} onPress={adicionar} />

        {regras.map((r) => (
          <View key={r.id} style={st.regra}>
            <View style={{ flex: 1 }}>
              <Text style={st.texto}><Text style={{ fontWeight: '700' }}>{FORCAS[r.forca]}:</Text> {r.texto}</Text>
              {!!r.contexto && <Text style={st.sub}>{rotulo(r.contexto)}</Text>}
            </View>
            <Pressable hitSlop={10} onPress={() => apagar(r)} role="button" aria-label={`Apagar regra: ${r.texto}`}><Text style={st.apagar}>✕</Text></Pressable>
          </View>
        ))}
        {regras.length === 0 && <Text style={st.sub}>Nenhuma regra ainda.</Text>}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  sub: { fontSize: 13, color: cor.textoSuave },
  rotulo: { fontSize: 14, fontWeight: '600', color: cor.texto },
  caixa: { minHeight: 56, borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 12, padding: 12, fontSize: 16, color: cor.texto },
  regra: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 12, borderRadius: 12, backgroundColor: cor.fundoSuave },
  texto: { fontSize: 15, color: cor.texto },
  apagar: { fontSize: 18, color: cor.textoSuave, padding: 8 },
});
