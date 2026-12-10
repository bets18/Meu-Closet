import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { KeyboardAvoidingView, StyleSheet, Text, TextInput, View } from 'react-native';

import { Botao, Titulo } from '@/components/ui';
import { credenciais, salvarCredenciais } from '@/lib/api';
import { cor } from '@/lib/tema';

export default function Entrar() {
  const [url, setUrl] = useState('');
  const [senha, setSenha] = useState('');
  const [erro, setErro] = useState('');
  const [carregando, setCarregando] = useState(false);

  useEffect(() => {
    credenciais().then((c) => setUrl(c.url));
  }, []);

  async function entrar() {
    setErro('');
    setCarregando(true);
    try {
      await salvarCredenciais(url, senha);
      router.replace('/armario');
    } catch (e: any) {
      setErro(e.message === 'Network request failed' ? 'Não achei o servidor nesse endereço' : e.message);
    } finally {
      setCarregando(false);
    }
  }

  return (
    <KeyboardAvoidingView behavior="padding" style={st.tela}>
      <Titulo>Seu guarda-roupa</Titulo>
      <Text style={st.ajuda}>Endereço do servidor (enquanto ele roda no PC, é algo como http://192.168.0.10:8000)</Text>
      <TextInput style={st.campo} value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false}
        keyboardType="url" placeholder="http://..." />
      <Text style={st.ajuda}>Senha</Text>
      <TextInput style={st.campo} value={senha} onChangeText={setSenha} secureTextEntry onSubmitEditing={entrar} />
      {!!erro && <Text style={{ color: cor.erro }}>{erro}</Text>}
      <View style={{ height: 8 }} />
      <Botao titulo="Entrar" onPress={entrar} carregando={carregando} desativado={!url || !senha} />
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  tela: { flex: 1, padding: 24, gap: 10, justifyContent: 'center', backgroundColor: cor.fundo },
  ajuda: { color: cor.textoSuave, fontSize: 13, marginTop: 8 },
  campo: { borderWidth: 1, borderColor: cor.borda, borderRadius: 10, padding: 12, fontSize: 16 },
});
