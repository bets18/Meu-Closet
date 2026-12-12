import { Image } from 'expo-image';
import * as ImagePicker from 'expo-image-picker';
import { router } from 'expo-router';
import { useState } from 'react';
import { Alert, FlatList, KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useHeaderHeight } from 'expo-router/react-navigation';

import { Botao } from '@/components/ui';
import { api } from '@/lib/api';
import { cor } from '@/lib/tema';

type Foto = { uri: string; nome: string; tipo: string };
type Grupo = { id: string; fotos: Foto[]; obs: string };

// lotes grandes vão em partes, para não travar a conexão (no navegador, a Vercel aceita até 4,5 MB por envio)
const FOTOS_POR_ENVIO = Platform.OS === 'web' ? 4 : 8;
let contador = 0;
const novoId = () => `g${contador++}`;

function paraFoto(a: ImagePicker.ImagePickerAsset, i: number): Foto {
  return { uri: a.uri, nome: a.fileName ?? `foto_${Date.now()}_${i}.jpg`, tipo: a.mimeType ?? 'image/jpeg' };
}

export default function Cadastrar() {
  const [grupos, setGrupos] = useState<Grupo[]>([]);
  const [selecionados, setSelecionados] = useState<string[]>([]);
  // No iOS o cabeçalho é translúcido e fica por cima do conteúdo: empurra a tela para baixo dele.
  const alturaCabecalho = useHeaderHeight();
  const topo = Platform.OS === 'ios' ? alturaCabecalho : 0;
  const [enviando, setEnviando] = useState<string | null>(null);

  const totalFotos = grupos.reduce((n, g) => n + g.fotos.length, 0);
  const adicionar = (assets: ImagePicker.ImagePickerAsset[]) =>
    setGrupos((gs) => [...gs, ...assets.map((a, i) => ({ id: novoId(), fotos: [paraFoto(a, i)], obs: '' }))]);

  async function escolherDaGaleria() {
    const r = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ['images'],
      allowsMultipleSelection: true,
      orderedSelection: true,
      selectionLimit: 60,
      quality: 0.8,
    });
    if (!r.canceled) adicionar(r.assets);
  }

  async function tirarFoto() {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) return Alert.alert('Sem acesso à câmera', 'Libere a câmera nos Ajustes do iPhone.');
    const r = await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.8 });
    if (!r.canceled) adicionar(r.assets);
  }

  const alternar = (id: string) =>
    setSelecionados((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  /** Junta as fotos selecionadas numa peça só (a 1ª tocada vira a frente). */
  function juntar() {
    const [alvo, ...resto] = selecionados;
    setGrupos((gs) => {
      const porId = Object.fromEntries(gs.map((g) => [g.id, g]));
      const fotos = selecionados.flatMap((id) => porId[id].fotos);
      const obs = selecionados.map((id) => porId[id].obs).filter(Boolean).join('; ');
      return gs.filter((g) => !resto.includes(g.id)).map((g) => (g.id === alvo ? { ...g, fotos, obs } : g));
    });
    setSelecionados([]);
  }

  function separar(id: string) {
    setGrupos((gs) =>
      gs.flatMap((g) => (g.id !== id ? [g] : g.fotos.map((f, i) => ({ id: i ? novoId() : g.id, fotos: [f], obs: i ? '' : g.obs })))),
    );
    setSelecionados([]);
  }

  const remover = (id: string) => {
    setGrupos((gs) => gs.filter((g) => g.id !== id));
    setSelecionados((s) => s.filter((x) => x !== id));
  };

  const mudarObs = (id: string, obs: string) => setGrupos((gs) => gs.map((g) => (g.id === id ? { ...g, obs } : g)));

  async function enviar() {
    // divide em partes de até FOTOS_POR_ENVIO fotos, sem separar fotos da mesma peça
    const partes: Grupo[][] = [];
    let atual: Grupo[] = [];
    let n = 0;
    for (const g of grupos) {
      if (atual.length && n + g.fotos.length > FOTOS_POR_ENVIO) {
        partes.push(atual);
        atual = [];
        n = 0;
      }
      atual.push(g);
      n += g.fotos.length;
    }
    if (atual.length) partes.push(atual);

    let lote: string | undefined;
    try {
      for (let i = 0; i < partes.length; i++) {
        setEnviando(`Enviando ${i + 1} de ${partes.length}…`);
        lote = (await api.enviarParte(partes[i], lote)).lote;
      }
      router.replace(`/lote/${lote}`);
    } catch (e: any) {
      Alert.alert('Não consegui enviar', `${e.message}${lote ? '\n\nO que já foi enviado está salvo em "Conferir peças".' : ''}`);
      if (lote) router.replace(`/lote/${lote}`);
    } finally {
      setEnviando(null);
    }
  }

  const umSelecionado = selecionados.length === 1 ? grupos.find((g) => g.id === selecionados[0]) : undefined;

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={{ flex: 1, backgroundColor: cor.fundo, paddingTop: topo }}>
      <View style={st.topo}>
        <Botao titulo="Escolher fotos" onPress={escolherDaGaleria} estilo={{ flex: 1 }} />
        <Botao titulo="Tirar foto" tipo="contorno" onPress={tirarFoto} estilo={{ flex: 1 }} />
      </View>

      {grupos.length === 0 ? (
        <Text style={st.vazio}>
          Escolha quantas fotos quiser. Cada foto vira uma peça. Se tiver frente e costas da mesma peça, toque nas duas e
          use "Juntar".
        </Text>
      ) : (
        <Text style={st.ajuda}>
          {grupos.length} {grupos.length === 1 ? 'peça' : 'peças'} · {totalFotos} fotos. Toque para selecionar.
        </Text>
      )}

      <FlatList
        data={grupos}
        keyExtractor={(g) => g.id}
        numColumns={3}
        contentContainerStyle={{ padding: 8, paddingBottom: 200 }}
        renderItem={({ item }) => {
          const sel = selecionados.indexOf(item.id);
          return (
            <Pressable onPress={() => alternar(item.id)} style={[st.celula, sel >= 0 && st.celulaSel]}
              role="button" aria-selected={sel >= 0}
              aria-label={`Peça com ${item.fotos.length} ${item.fotos.length === 1 ? 'foto' : 'fotos'}${sel >= 0 ? `, selecionada (${sel + 1}ª)` : ''}`}>
              <Image source={{ uri: item.fotos[0].uri }} style={st.miniatura} contentFit="cover" />
              {item.fotos.length > 1 && <Text style={st.selo}>{item.fotos.length} fotos</Text>}
              {!!item.obs && <Text style={st.seloObs}>✎ obs</Text>}
              {sel >= 0 && <Text style={st.ordem}>{sel + 1}</Text>}
              <Pressable hitSlop={10} onPress={() => remover(item.id)} style={st.x} role="button" aria-label="Remover esta peça">
                <Text style={{ color: '#fff', fontSize: 14 }}>✕</Text>
              </Pressable>
            </Pressable>
          );
        }}
      />

      <View style={st.rodape}>
        {umSelecionado && (
          <TextInput
            style={st.obs}
            placeholder="Observação (opcional): ex. vai quase até o chão, amarra no pescoço"
            placeholderTextColor={cor.textoSuave}
            value={umSelecionado.obs}
            onChangeText={(t) => mudarObs(umSelecionado.id, t)}
            multiline
          />
        )}
        {selecionados.length > 0 && (
          <View style={{ flexDirection: 'row', gap: 8 }}>
            {selecionados.length > 1 && (
              <Botao titulo={`Juntar ${selecionados.length} numa peça`} tipo="contorno" onPress={juntar} estilo={{ flex: 1 }} />
            )}
            {umSelecionado && umSelecionado.fotos.length > 1 && (
              <Botao titulo="Separar fotos" tipo="contorno" onPress={() => separar(umSelecionado.id)} estilo={{ flex: 1 }} />
            )}
          </View>
        )}
        <Botao
          titulo={enviando ?? `Cadastrar ${grupos.length} ${grupos.length === 1 ? 'peça' : 'peças'}`}
          onPress={enviar}
          desativado={!grupos.length || !!enviando}
        />
      </View>
    </KeyboardAvoidingView>
  );
}

const st = StyleSheet.create({
  topo: { flexDirection: 'row', gap: 8, padding: 12 },
  vazio: { color: cor.textoSuave, padding: 24, textAlign: 'center', lineHeight: 20 },
  ajuda: { color: cor.textoSuave, paddingHorizontal: 14, fontSize: 13 },
  celula: { flex: 1 / 3, padding: 4, borderRadius: 12 },
  celulaSel: { backgroundColor: cor.destaque },
  miniatura: { aspectRatio: 3 / 4, borderRadius: 10, backgroundColor: cor.fundoSuave },
  selo: { position: 'absolute', top: 10, left: 10, backgroundColor: 'rgba(0,0,0,0.6)', color: '#fff', fontSize: 11,
    paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6, overflow: 'hidden' },
  seloObs: { position: 'absolute', bottom: 10, left: 10, backgroundColor: 'rgba(0,0,0,0.6)', color: '#fff', fontSize: 11,
    paddingHorizontal: 6, paddingVertical: 2, borderRadius: 6, overflow: 'hidden' },
  ordem: { position: 'absolute', bottom: 10, right: 10, backgroundColor: cor.destaque, color: '#fff', fontWeight: '700',
    width: 22, height: 22, borderRadius: 11, textAlign: 'center', lineHeight: 22, overflow: 'hidden' },
  x: { position: 'absolute', top: 8, right: 8, backgroundColor: 'rgba(0,0,0,0.55)', width: 28, height: 28,
    borderRadius: 14, alignItems: 'center', justifyContent: 'center' },
  rodape: { position: 'absolute', left: 0, right: 0, bottom: 0, padding: 12, paddingBottom: 32, gap: 8,
    backgroundColor: cor.fundo, borderTopWidth: 1, borderTopColor: cor.borda },
  obs: { borderWidth: 1, borderColor: cor.bordaCampo, borderRadius: 10, padding: 10, minHeight: 44, fontSize: 16, color: cor.texto },
});
