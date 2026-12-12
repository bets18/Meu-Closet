import { Image } from 'expo-image';
import * as ImagePicker from 'expo-image-picker';
import { useHeaderHeight } from 'expo-router/react-navigation';
import { useEffect, useState } from 'react';
import { Alert, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { Botao } from '@/components/ui';
import { api, fonteFoto } from '@/lib/api';
import { cor } from '@/lib/tema';

type Foto = { uri: string; nome: string; tipo: string };

// O seu manequim: a IA cria uma modelo-base com o seu corpo, e todos os looks são vestidos nela.
export default function Manequim() {
  const [atual, setAtual] = useState<string | null>(null);
  const [foto, setFoto] = useState<Foto | null>(null);
  const [descricao, setDescricao] = useState('');
  const [criando, setCriando] = useState(false);
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;

  useEffect(() => { api.manequim().then((m) => setAtual(m?.arquivo ?? null)).catch(() => {}); }, []);

  async function escolher(camera: boolean) {
    if (camera && !(await ImagePicker.requestCameraPermissionsAsync()).granted) return;
    const r = camera
      ? await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.8 })
      : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.8 });
    const a = r.assets?.[0];
    if (a) setFoto({ uri: a.uri, nome: a.fileName ?? `eu_${Date.now()}.jpg`, tipo: a.mimeType ?? 'image/jpeg' });
  }

  async function criar() {
    setCriando(true);
    try {
      const m = await api.criarManequim(descricao.trim(), foto ?? undefined);
      setAtual(m.arquivo);
      setFoto(null);
      Alert.alert('Pronto!', 'Os próximos looks vão ser vestidos nela. Nos looks que você já aprovou, toque em "Refazer imagem".');
    } catch (e: any) {
      Alert.alert('Não deu para criar', e.message);
    } finally {
      setCriando(false);
    }
  }

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <ScrollView contentContainerStyle={{ padding: 16, gap: 12, paddingBottom: 48 }}
        keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets>
        {atual ? (
          <>
            <Text style={st.rotulo}>Seu manequim hoje</Text>
            <Image source={fonteFoto(atual)} style={st.imagem} contentFit="contain" />
            <Text style={st.sub}>Não ficou parecida? Mande outra foto ou ajuste a descrição e crie de novo.</Text>
          </>
        ) : (
          <Text style={st.sub}>
            A IA cria uma modelo com o seu corpo (altura, formas, tom de pele, cabelo) e veste os looks nela.
          </Text>
        )}

        <Text style={st.rotulo}>1. Uma foto sua de corpo inteiro (opcional)</Text>
        <Text style={st.sub}>De frente, em pé, com roupa justa e boa luz. Ela só é enviada ao Gemini para criar a modelo.</Text>
        {foto && <Image source={{ uri: foto.uri }} style={[st.imagem, { width: '50%' }]} contentFit="cover" />}
        <View style={{ flexDirection: 'row', gap: 8 }}>
          <Botao titulo="Tirar foto" tipo="contorno" estilo={{ flex: 1 }} onPress={() => escolher(true)} />
          <Botao titulo="Da galeria" tipo="contorno" estilo={{ flex: 1 }} onPress={() => escolher(false)} />
        </View>

        <Text style={st.rotulo}>2. Como você é</Text>
        <TextInput style={st.caixa} value={descricao} onChangeText={setDescricao} multiline
          placeholder="ex.: 1,62 m, corpo violão, quadril largo, pele morena clara, cabelo cacheado castanho na altura do ombro"
          placeholderTextColor={cor.textoSuave} />

        <Botao titulo={atual ? 'Criar de novo' : 'Criar meu manequim'} carregando={criando}
          desativado={!foto && !descricao.trim()} onPress={criar} />
        {criando && <Text style={st.sub}>Criando… leva uns 30 segundos.</Text>}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  rotulo: { fontSize: 15, fontWeight: '600', color: cor.texto },
  sub: { fontSize: 13, color: cor.textoSuave },
  caixa: { minHeight: 72, borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 12, padding: 12, fontSize: 16, color: cor.texto },
  imagem: { width: '100%', aspectRatio: 3 / 4, borderRadius: 14, backgroundColor: cor.fundoSuave, alignSelf: 'center' },
});
