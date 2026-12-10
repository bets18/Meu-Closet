import { Text, View } from 'react-native';

import { cor } from '@/lib/tema';

export default function Tela() {
  return (
    <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: 32 }}>
      <Text style={{ color: cor.textoSuave, textAlign: 'center' }}>Aqui vão ficar as sugestões do que comprar. Por enquanto, comece cadastrando suas peças no +.</Text>
    </View>
  );
}
