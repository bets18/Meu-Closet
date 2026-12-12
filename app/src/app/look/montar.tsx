import { router } from 'expo-router';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput } from 'react-native';

import { LookEmpilhado } from '@/components/look';
import { Botao } from '@/components/ui';
import { api, type Peca } from '@/lib/api';
import { cor } from '@/lib/tema';

// "Só ver montado": você escolhe as peças e vê o look empilhado, sem IA (grátis).
// Pode guardar assim ou pedir a imagem no manequim.
export default function MontarLook() {
  const [armario, setArmario] = useState<Peca[]>([]);
  const [pecas, setPecas] = useState<Peca[]>([]);
  const [nome, setNome] = useState('');
  const [salvando, setSalvando] = useState<'guardar' | 'imagem' | null>(null);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => {
    api.listar().then(setArmario).catch(() => {});
  }, []);

  function trocar(ids: number[]) {
    const por = new Map([...armario, ...pecas].map((p) => [p.id, p]));
    setPecas(ids.map((i) => por.get(i)).filter((p): p is Peca => !!p));
  }

  async function guardar(comImagem: boolean) {
    setSalvando(comImagem ? 'imagem' : 'guardar');
    try {
      const look = await api.montarLook(pecas.map((p) => p.id), nome.trim() || undefined);
      if (comImagem) await api.aprovarLook(look.id);
      router.replace(`/look/${look.id}`);
    } catch (e: any) {
      Alert.alert('Não deu para guardar', e.message);
      setSalvando(null);
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
        keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
        <Text style={st.sub}>
          {pecas.length ? 'Toque numa peça para trocar, no ✕ para tirar.' : 'Toque em "+ Pôr outra peça" para começar.'}
        </Text>
        <LookEmpilhado pecas={pecas} editando aoTrocar={trocar} />
        {pecas.length > 0 && (
          <>
            <TextInput
              style={st.caixa}
              value={nome}
              onChangeText={setNome}
              placeholder="Nome do look (opcional)"
              placeholderTextColor={cor.textoSuave}
            />
            <Botao titulo="Guardar (grátis)" carregando={salvando === 'guardar'} desativado={salvando !== null}
              onPress={() => guardar(false)} />
            <Botao titulo="Guardar e ver no manequim (US$ 0,04)" tipo="contorno" carregando={salvando === 'imagem'}
              desativado={salvando !== null} onPress={() => guardar(true)} />
          </>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  sub: { fontSize: 13, color: cor.textoSuave },
  caixa: { borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 12, padding: 12, fontSize: 16, color: cor.texto },
});
