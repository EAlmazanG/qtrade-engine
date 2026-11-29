# Costes de operar desde España o Francia

Evaluación del 29 de noviembre de 2026 para cuentas minoristas directas. Complementa la [evaluación de plataformas](platform-evaluation.md). Las cifras son por lado salvo que se indique ida y vuelta. Las tarifas públicas describen mercados y planes concretos. El permiso de la cuenta, el coste previo de la orden, el extracto y la tarifa contractual prevalecen para una operación real.

## Residencia y disponibilidad

| Plataforma | Cuenta desde España | Cuenta desde Francia |
| --- | --- | --- |
| Interactive Brokers (IBKR) | IBKR identifica a IBKR Ireland para residentes españoles. Confirmar permisos, plan y routing; la tarifa BME depende del mercado de ejecución. | Confirmar entidad y permisos en el alta. Los ejemplos para Euronext Paris se refieren a ese mercado y también sirven para evaluar órdenes allí desde una cuenta española con el mismo plan. |
| Saxo | España aparece entre los países atendidos. Obtener el tarifario de la cuenta española, incluidos datos y custodia. | Se ha localizado el tarifario de Saxo Banque Francia, aplicable desde el 5 de mayo de 2026. Las cifras de Saxo del informe son de esa cuenta. |
| Alpaca | Acceso directo sujeto a confirmación de Alpaca para país y producto. Las condiciones de una integración vía socio pueden ser otras. | Misma comprobación para acciones, opciones y cripto por separado. El pasaporte europeo anunciado incluye servicios a través de socios y no acredita por sí solo la elegibilidad de una cuenta directa. |
| Kraken Pro | Comprobar contratación EEE, pares, permisos y tarifa efectiva. Derivados tienen alta y condiciones propias. | Mismo proceso. En el EEE, xStocks se ofrece con limitaciones a través de Convert y carece de acceso al libro de Kraken Pro/API. |

Fuentes de disponibilidad. [IBKR España](https://www.interactivebrokers.com/support/faq/content/information-relating-spanish-tax-form-1163235153) · [Saxo países](https://www.help.saxo/hc/en-gb/articles/10611416570269-Which-countries-are-serviced-by-Saxo) · [Saxo Francia tarifas](https://www.home.saxo/fr-fr/legal/documents/documents) · [Alpaca países](https://alpaca.markets/support/countries-alpaca-is-available) · [Alpaca en el EEE](https://alpaca.markets/blog/alpaca-completes-eea-passporting-to-29-countries-expanding-access-to-regulated-investment-services-across-europe/) · [Kraken derivados EEE](https://support.kraken.com/articles/derivatives-eligibility-requirements-eea) · [Kraken xStocks](https://support.kraken.com/articles/xstocks-availability).

El cambio de residencia puede afectar entidad, permisos, fiscalidad y precios de la cuenta. El impuesto francés sobre transacciones financieras es del **0,40 %** para las adquisiciones sujetas. El español es del **0,20 %** para las adquisiciones sujetas. Aplicar cada impuesto según el emisor y la operación, comprobando lista vigente, neteo y exenciones. Las simulaciones de abajo muestran el supuesto de adquisición gravada una vez sobre el importe de la compra. El impuesto personal sobre la renta queda fuera del modelo de ejecución. [BOFiP Francia](https://bofip.impots.gouv.fr/bofip/14605-PGP.html/ACTU-2025-00034) · [BOE España](https://www.boe.es/eli/es/l/2020/10/15/5/con).

## Tarifas por activo y volumen

### IBKR · acciones, ETF y ETP cotizados

- **Euronext Paris, Pro Tiered.** 0,05 % hasta 50 M EUR al mes, 0,03 % hasta 100 M, 0,02 % hasta 500 M y 0,015 % a partir de ahí. Mínimo de 1,25 EUR y máximo de 29 EUR para la comisión indicada. Añadir bolsa, compensación y demás cargos aplicables. Fixed SmartRouting publica 0,05 % con mínimo de 3 EUR.
- **BME, acciones enteras.** Fixed SmartRouting 0,05 % con mínimo de 3 EUR. Direct 0,10 % con mínimo de 4 EUR. La tabla BME publica Tiered como no disponible. Las fracciones elegibles tienen condiciones propias.
- **EE. UU.** Pro Tiered cobra 0,0035/0,0020/0,0015/0,0010/0,0005 USD por acción para hasta 300 mil, 3 M, 20 M, 100 M y más de 100 M acciones al mes, respectivamente. Mínimo de 0,35 USD y tope de 1 % para la comisión indicada, más cargos de terceros. Fixed empieza en 0,005 USD por acción, mínimo de 1 USD y tope de 1 %. Lite está limitado a residentes de EE. UU. Consultar excepciones por ETF, fracciones y tipo de routing.

[Tarifas de acciones y ETF de IBKR](https://www.interactivebrokers.com/en/pricing/commissions-stocks.php).

### IBKR · derivados, divisas, renta fija, fondos y cripto

| Activo | Comisión publicada y unidad que importa |
| --- | --- |
| Opciones sobre índices de Francia y España | Tiered 0,90/0,60/0,40/0,25 EUR por contrato en escalones de hasta 1.000, 10.000, 20.000 y más de 20.000 contratos al mes. Se añaden tasas de mercado. Ejemplo CAC 40 de IBKR, 1,23 EUR por contrato y lado con tasas. Fixed de Francia 1,50 EUR y España 0,80 EUR para opciones de índice. |
| Opciones sobre acciones europeas | Francia y España Tiered 1,00/0,70/0,40/0,25 EUR por contrato en escalones de hasta 8.000, 40.000, 80.000 y más de 80.000 contratos al mes, más tasas. Miniopciones de París tienen su propia escala. |
| Opciones de EE. UU. | Pro Tiered, primer escalón hasta 10.000 contratos/mes, 0,25/0,50/0,65 USD por contrato para primas inferiores a 0,05 USD, de 0,05 a menos de 0,10 USD y a partir de 0,10 USD, respectivamente. Mínimo publicado de 1 USD por orden y cargos externos. De 10.001 a 50.000 contratos, 0,25 USD para prima inferior a 0,05 USD y 0,50 USD para el resto. De 50.001 a 100.000, 0,25 USD. Por encima, 0,15 USD. Confirmar routing y excepciones. |
| Futuros sobre índices, materias primas, tipos y otros | Tarifa por contrato y mercado. Ejemplo Fixed de IBKR para IBEX 35, 3 EUR por lado, y Mini IBEX, 0,90 EUR. Ejemplo Tiered con tasas, 2,20 EUR y 0,95 EUR, respectivamente. Para otros contratos usar especificación, tramos, tasas, multiplicador y tick. |
| FX spot | 0,20/0,15/0,10/0,08 puntos básicos sobre nocional a escalones mensuales de hasta 1.000 M, 2.000 M, 5.000 M y más de 5.000 M USD. Mínimos de 2/1,50/1,25/1 USD. La conversión automática de divisa y las posiciones apalancadas necesitan cotización y permisos propios. |
| Bonos soberanos y corporativos | Una tabla europea publica 0,10 % del importe negociado hasta 50.000 EUR con mínimo de 2 EUR. La tabla OTC europea aplica 0,10 % al primer tramo de 8.500 EUR de facial, con mínimo de 1 EUR y tope publicado. Confirmar ISIN, venue, mínimo de contratación, bid/ask y si la orden es electrónica. |
| Fondos tradicionales | Existen fondos NTF. Para muchos fondos fuera de EE. UU. la referencia es 4,95 EUR o 4,95 GBP según denominación. Aplicar las excepciones de la lista y los gastos del fondo. |
| Cripto spot | Tarifa pública de 0,18 % hasta 100.000 USD mensuales, 0,15 % hasta 1 M USD y 0,12 % por encima. Mínimo de 1,75 USD por orden, limitado al 1 % de la operación. Confirmar proveedor, acceso regulado y elegibilidad de API en la cuenta europea. |
| CFD de acciones, índices y otros | Cotizar por subyacente y cuenta. Añadir spread, interés de posiciones nocturnas y préstamo para cortos si aplica. Mantener fuera de los ejemplos de acciones al contado. |

[Opciones](https://www.interactivebrokers.com/en/pricing/commissions-options.php) · [Futuros](https://www.interactivebrokers.com/en/pricing/commissions-futures.php) · [FX](https://www.interactivebrokers.com/en/pricing/commissions-spot-currencies.php) · [Bonos](https://gdcdyn.interactivebrokers.com/en/pricing/commissions-bonds.php?region=europe) · [Fondos](https://www.interactivebrokers.com/en/pricing/commissions-mutual-funds.php) · [Cripto](https://www.interactivebrokers.com/en/pricing/commissions-cryptocurrencies.php) · [CFD](https://www.interactivebrokers.com/support/faq/content/commissions-apply-cfd-trades-1511705387).

### Saxo · tarifas de la cuenta francesa

Los tres valores de cada fila corresponden a Classic, Platinum y VIP. Confirmar cómo se obtiene y conserva cada categoría. En las simulaciones de volúmenes minoristas se usa Classic.

| Activo | Tarifa o coste contractual publicado |
| --- | --- |
| Acciones Euronext Paris, Bruselas, Ámsterdam y Lisboa | 0,08/0,05/0,03 %, mínimo común 2 EUR. |
| Acciones BME | 0,08/0,05/0,03 %, mínimo común 5 EUR. |
| Acciones Nasdaq, NYSE y AMEX | 0,08/0,05/0,03 %, mínimo común 1 USD. Para otros mercados o acciones con tarifa por título usar la tabla correspondiente. |
| ETF, ETN y ETP | Euronext 0,08/0,05/0,03 %, mínimo común 2 EUR según tarifario francés. Verificar por plaza e ISIN. Incluir spread, TER cuando corresponda y, para ETP cripto, los gastos y la estructura de la exposición. |
| Bonos soberanos y corporativos | 0,20/0,10/0,05 %, mínimo común 20 EUR para las categorías listadas. Cotizar diferencial y unidad mínima de negociación. |
| Futuros en EUR o USD | 3/2/1 EUR o USD por contrato según divisa, más tasas de bolsa. Añadir financiación que corresponda, datos y rollover. |
| Opciones listadas | En EUR, 0,75 EUR por contrato en las tres categorías. En USD, 2/1/0,75 USD. Consultar bolsa, liquidación y ejercicio por contrato. |
| FX spot y opciones de divisas | EUR/USD spot con spreads indicativos de 1,5/1,1/0,7 pips y posible cargo de ticket desde 3 USD bajo el mínimo específico del par. FX options, forwards y metales necesitan la cotización correspondiente. Añadir Tom/Next para posiciones mantenidas. |
| CFD | En BME, CFD sobre acciones/ETF 0,12/0,10/0,08 % con mínimos 12/10/8 EUR. Para CFD de índices, materias primas y bonos, usar el spread y condiciones del contrato. Incluir financiación, ajustes y préstamo cuando corresponda. |
| Fondos y exposición a cripto | Fondos sin comisión de intermediación según la referencia francesa, con gastos del gestor según fondo. Para exposición a cripto evaluar el ETP o derivado permitido. Sin tarifa de spot cripto directo validada en esta cuenta. |

La conversión se publica al 0,25 %. Si se convierte el contravalor completo a la entrada y a la salida, el impacto se aproxima al 0,50 % de la posición. Las subcuentas en divisa y la frecuencia real de conversiones cambian esa imputación. [Tarifario oficial de Saxo Banque Francia](https://www.home.saxo/-/media/documents/regional/fr-fr/manuals/brochure-tarifaire-generale-2026.pdf?revision=2996f32d-c87a-4efc-9596-658f98c61848) · [Costes generales](https://www.home.saxo/fr-fr/rates-and-conditions/commissions-charges-and-margin-schedule/).

### Alpaca · valores estadounidenses y cripto

| Activo | Comisión y coste que hay que presupuestar |
| --- | --- |
| Acciones y ETF de EE. UU. | Comisión base de 0 USD en las órdenes elegibles de una cuenta directa estándar. Hay cargos regulatorios, entre ellos SEC de 20,60 USD por 1 M USD vendido según el tarifario consultado, más los que correspondan por acción y ruta. Elite Smart Router y cuentas vía socios tienen tablas separadas. El tarifario agrega las tasas por tipo, día y cuenta, con redondeo al céntimo superior. |
| Opciones de EE. UU. | Base de 0 USD para opciones sobre acciones elegibles en el programa estándar, más tasas de industria y regulación. El tarifario publica OCC de 0,025 USD por contrato donde corresponda; las opciones sobre índices listadas añaden 0,50 USD por contrato. Consultar liquidación, tipo de cliente y número de patas. |
| Cripto spot | Volumen móvil de 30 días en USD. Maker/taker en los escalones 0, 100 mil, 500 mil, 1 M, 10 M, 25 M, 50 M y 100 M USD son 0,15/0,25 %, 0,12/0,22 %, 0,10/0,20 %, 0,08/0,18 %, 0,05/0,15 %, 0,02/0,13 %, 0,02/0,12 % y 0/0,10 %. Sujeto a acceso efectivo desde el país. |
| Acciones y ETF europeos, FX, futuros, bonos, fondos y CFD | Sin oferta minorista directa comparable verificada para esta selección. El cambio de divisa para financiar la cuenta es un coste de tesorería, con un canal que publica 1,50 % y tope de 40 USD. |

Para acciones, Alpaca publica datos básicos de IEX y una suscripción de 99 USD/mes para acceso consolidado SIP en la oferta individual revisada. En opciones, distinguir el feed indicativo del feed OPRA. Con 100 vueltas al mes, 99 USD de datos representan 0,99 USD por vuelta si se atribuye toda la cuota a esa estrategia. [Tarifario de intermediación](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf) · [Cripto](https://docs.alpaca.markets/us/docs/crypto-fees) · [Datos](https://docs.alpaca.markets/us/docs/about-market-data-api) · [Transferencias](https://alpaca.markets/support/currencycloud-transfer-questions).

### Kraken Pro · cripto, FX del libro y derivados

| Activo | Comisión y escala |
| --- | --- |
| Cripto spot general | Maker/taker al inicio 0,40/0,80 %. A 2.500 USD de volumen spot elegible en 30 días, 0,30/0,60 %; a 10.000, 0,22/0,38 %; a 25.000, 0,20/0,35 %; a 50.000, 0,15/0,30 %; a 100.000, 0,12/0,25 %; a 250.000, 0,10/0,22 %; a 500.000, 0,08/0,20 %. La tabla llega a 0/0,05 % a 500 M USD por la vía spot. También hay umbrales alternativos y descuentos para ciertos pares. |
| Stablecoins, pares FX y activos vinculados | Tabla separada para los pares que clasifica Kraken, en ambos lados 0,20/0,16/0,12/0,08/0,04/0,02 % a partir de 0/50 mil/100 mil/250 mil/500 mil/1 M USD respectivamente. Verificar clasificación y disponibilidad EEE por par. |
| Spot con margen | Comisión spot más apertura de préstamo y rollover cada cuatro horas según el activo y condiciones. El stop se evalúa sobre la exposición total. |
| Futuros y perpetuos | Tabla principal desde 0,02 % maker y 0,05 % taker sobre nocional. Referencias por volumen de futuros, a 5 M USD, 0,0175/0,045 %, y a 10 M, 0,015/0,040 %. La guía EEE indica que el descuento spot y derivados no se traslada entre mercados, aunque la tabla general anuncia tramos cruzados. Para EEE modelar tramos separados hasta verificar en la cuenta. Presupuestar funding, conversión de colateral e intereses y simular liquidaciones. |
| Perpetuos sobre acciones, índices, materias primas o xStocks | En cuentas EEE elegibles, tramo promocional inicial 0,02/0,05 % desde el 12 de noviembre de 2026 hasta el 10 de febrero de 2027. Revalidar tarifa posterior, funding y condiciones de cada índice de referencia. |
| Acciones, ETF, bonos, fondos y opciones listadas | Sin oferta automatizable equivalente verificada desde España o Francia. xStocks vía Convert se mantiene fuera del motor de ejecución por API. |

La transición de *fee schedule* spot se hizo efectiva el 9 de julio de 2026. Para backtesting de periodos anteriores, reproducir la tabla histórica cuando haya evidencia y comparar la misma estrategia con la tabla actual. [Tarifario Pro](https://www.kraken.com/pro/fees) · [Cambio de tramos](https://support.kraken.com/articles/cross-platform-fee-tier-changes) · [Derivados EEE](https://support.kraken.com/in/articles/fees-for-derivatives-trading-eea) · [xStocks](https://support.kraken.com/articles/xstocks-availability).

## Tamaño mínimo y horizonte de la estrategia

Sea `P` el nocional inicial y `B` el presupuesto de costes como fracción de `P`. Para una compra y una venta con el mismo nocional aproximado y una comisión igual por lado de tipo máximo entre mínimo fijo `m` y tasa `t × P`, el coste relativo es `2 × max(m/P, t) + k`. `k` recoge spread, deslizamiento, impuestos y otros costes proporcionales en el escenario. Si `B < 2t + k`, ningún tamaño cumple. Si `B >= 2t + k` y `B > k`, el mínimo es `2m / (B - k)`. Con un coste fijo adicional por vuelta `F`, el mínimo es el mayor de `(2m + F)/(B - k)` y `F/(B - k - 2t)` cuando ambos denominadores son positivos. En el simulador usar nocionales y tarifas efectivos de cada fill.

### Acciones europeas · efecto del mínimo y los impuestos

Cada columna muestra comisión de compra y venta más **0,10 %** hipotético por spread y deslizamiento de la vuelta. A estas cifras se suman tasas de terceros de IBKR Tiered si aplican. Ejemplos en EUR sin convertir la divisa.

| Ruta | 250 EUR | 1.000 EUR | 5.000 EUR | 10.000 EUR |
| --- | ---: | ---: | ---: | ---: |
| IBKR Euronext Tiered | 1,10 % | 0,35 % | 0,20 % | 0,20 % |
| Saxo Francia Euronext Classic | 1,70 % | 0,50 % | 0,26 % | 0,26 % |
| IBKR BME Fixed Smart | 2,50 % | 0,70 % | 0,22 % | 0,20 % |
| Saxo Francia BME Classic | 4,10 % | 1,10 % | 0,30 % | 0,26 % |

Los presupuestos siguientes son ilustrativos. Para cada estrategia, fijar cuánto del movimiento bruto esperado puede consumir la ejecución y comprobar sensibilidad fuera de muestra. Los importes se redondean al euro superior. «Sin tamaño» indica que la fricción proporcional ya supera el presupuesto.

| Ruta | Corto, hasta 0,15 % por vuelta | Medio, hasta 0,35 % | Largo, hasta 1,00 % |
| --- | ---: | ---: | ---: |
| IBKR Euronext sin TTF | Sin tamaño | 1.000 EUR | 278 EUR |
| Saxo Francia Euronext sin TTF | Sin tamaño | 1.600 EUR | 445 EUR |
| IBKR BME sin ITF | Sin tamaño | 2.400 EUR | 667 EUR |
| Saxo Francia BME sin ITF | Sin tamaño | 4.000 EUR | 1.112 EUR |
| IBKR Euronext con TTF de 0,40 % | Sin tamaño | Sin tamaño | 500 EUR |
| Saxo Francia Euronext con TTF de 0,40 % | Sin tamaño | Sin tamaño | 800 EUR |
| IBKR BME con ITF de 0,20 % | Sin tamaño | Sin tamaño | 858 EUR |
| Saxo Francia BME con ITF de 0,20 % | Sin tamaño | Sin tamaño | 1.429 EUR |

### Cómo aplicar el cálculo en cada activo

| Activo | Corto plazo | Medio y largo plazo |
| --- | --- | --- |
| Acciones y ETF | En EE. UU., con 100 acciones a 10 USD, IBKR Tiered añade 0,70 USD de comisión base por vuelta, 0,07 % de 1.000 USD. Saxo Classic añade 2 USD, 0,20 %. Alpaca estándar puede cobrar 0 USD de comisión base, con tasas, spread y datos aparte. En una acción de 10 USD, 0,0035 USD por título y lado dejan un suelo aproximado del 0,07 % una vez superado el mínimo de IBKR. | Cambios de divisa y TTF/ITF pesan aunque baje la rotación. Registrar el coste de conversión al flujo que lo origina. Para ETF/ETP añadir el TER prorrateado si la serie de precios usada aún no lo incorpora. |
| Cripto spot | Una vuelta en Kraken Pro tramo inicial cuesta 0,80 % maker/maker, 1,20 % maker/taker o 1,60 % taker/taker. Alpaca primer tramo cuesta 0,30/0,40/0,50 % respectivamente. Por encima del mínimo del mercado, aumentar el ticket a igual tramo conserva esas proporciones. | Con IBKR en el 0,18 % por lado, el mínimo de 1,75 USD domina hasta aproximadamente 972 USD por orden, salvo el tope de 1 % en órdenes pequeñas. Para comisión por vuelta de hasta 1 %, el mínimo ilustrativo es 350 USD antes de fricción adicional. En Kraken, alcanzar tramos depende del volumen elegible acumulado, no del tamaño aislado de la siguiente orden. |
| Opciones | Dividir coste por la prima en dinero y por el riesgo del conjunto. Con prima de 0,20 USD y multiplicador de 100, una vuelta de un contrato con mínimo IBKR de 1 USD por orden consume al menos el 10 % de la prima de 20 USD. Saxo Classic a 2 USD por lado consume 20 %. Repetir por patas, con bid/ask observados. | Valorar vencimiento, volatilidad, ejercicio y asignación. Para estrategias que venden opciones, comparar costes con el riesgo de la posición y el retorno de la estrategia completa. |
| Futuros listados y perpetuos | En Mini IBEX Fixed el coste base de 1,80 EUR representa el 9 % de un stop monetario ilustrativo de 20 EUR por contrato, antes de spread. Añadir un tick por vuelta si es la estimación de cruce y deslizamiento adecuada. En Kraken derivados, la vuelta taker del tramo inicial cuesta 0,10 % sobre nocional, antes de spread y funding. | Añadir rollover, carry y funding realizado. El margen depositado sirve para calcular el rendimiento del capital y el riesgo de liquidación. El nocional sirve para imputar costes porcentuales. |
| FX spot y metales | En IBKR, 4 USD de comisión por vuelta al mínimo son 0,40 %, 0,04 % y 0,008 % para nocionales de 1.000, 10.000 y 50.000 USD, antes de spread. Para Saxo, un spread de 1,5 pips en EUR/USD a 1,10 son unos 0,014 % por vuelta a spread constante, antes de ticket y deslizamiento. | Añadir Tom/Next, intereses de saldos y días de ajuste. Modelar divisa de cuenta y exposición cambiaria por separado. |
| Bonos y fondos | En Saxo Classic, 40 EUR por vuelta en bonos equivalen a 4 % de 1.000 EUR o 0,40 % de 10.000 EUR antes de spread. Para un fondo con 4,95 EUR de comisión por lado, el mínimo de comisión sola al 1 % es 990 EUR. | Comparar rentabilidad a vencimiento o rendimiento total neto, incluyendo spread, costes del fondo y cupones. Reproducir negociación mínima, cortes de NAV y fecha de liquidación antes de usar una señal sobre fondos. |
| CFD y posiciones cortas | Usar el ticket y spread del instrumento. En Saxo Classic BME, dos mínimos de 12 EUR suman 2,40 % para 1.000 EUR de nocional antes de spread. | El coste de financiar y prestar el subyacente se acumula según tiempo y tipo. Verificar también ajustes de dividendos, disponibilidad de préstamo y aumentos de margen. |

### Umbrales comparables por clase

Estos son filtros sobre **comisión y costes expresamente indicados**. Gastar todo el presupuesto en ese componente deja cero margen para el resto. El nocional debe cumplir el mínimo económico y el lote real. En opciones, el umbral es la prima monetaria por contrato. En futuros, la unidad es la distancia al stop en dinero por contrato, con un presupuesto de coste de 10 % de ese riesgo.

| Escenario | Corto 0,15 % | Medio 0,35 % | Largo 1,00 % |
| --- | ---: | ---: | ---: |
| Acción de EE. UU. a 10 USD, IBKR Tiered, base | 470 USD | 200 USD | 70 USD |
| Acciones de EE. UU., Saxo Classic, base y saldo en USD | Sin tamaño | 572 USD | 200 USD |
| Acciones de EE. UU., Alpaca, solo cuota SIP repartida entre 100 vueltas | 660 USD | 283 USD | 99 USD |
| Cripto spot, Alpaca inicial, taker/taker | Sin tamaño | Sin tamaño | Cualquier ticket admitido |
| Cripto spot, IBKR inicial, comisión sola | Sin tamaño | Sin tamaño | 350 USD |
| Cripto spot, Kraken inicial, maker/maker | Sin tamaño | Sin tamaño | Cualquier ticket admitido |
| Cripto spot, Kraken inicial, taker/taker | Sin tamaño | Sin tamaño | Sin tamaño |
| Cripto spot, Kraken a 10.000 USD de volumen elegible, taker/taker | Sin tamaño | Sin tamaño | Cualquier ticket admitido |
| Stablecoins/FX del libro de Kraken, tramo inicial | Sin tamaño | Sin tamaño | Cualquier ticket admitido |
| FX spot IBKR, comisión sola en USD | 2.667 USD | 1.143 USD | 400 USD |
| Bonos IBKR, ejemplo electrónico al 0,10 % con mínimo 2 EUR | Sin tamaño | 1.143 EUR | 400 EUR |
| Bonos Saxo Francia Classic | Sin tamaño | Sin tamaño | 4.000 EUR |
| Fondo IBKR a 4,95 EUR por lado | 6.600 EUR | 2.829 EUR | 990 EUR |
| CFD BME Saxo Francia Classic, sin financiación | Sin tamaño | 6.858 EUR | 2.400 EUR |

Con 500 USD por lado, una vuelta completa de Kraken aporta unos 1.000 USD de volumen spot si ambas ejecuciones son elegibles. El primer umbral de 2.500 USD se cruza en tres vueltas de ese tamaño dentro de la ventana y el de 10.000 USD en diez, suponiendo un nocional estable. Para Alpaca, la primera mejora a 100.000 USD equivale a unas cien vueltas de ese tamaño partiendo de cero. Son equivalencias de actividad para simular la tarifa, con aplicación del tramo según la secuencia real de fills y su caducidad.

Si Saxo convierte todo el contravalor en ambas operaciones de una acción de EE. UU., el suelo aproximado sube del 0,16 % al 0,66 % antes de spread. En ese escenario ningún ticket entra en el presupuesto medio del 0,35 %. Con el presupuesto largo del 1,00 %, harían falta aproximadamente 400 USD para cubrir solo comisión y conversión.

En las opciones de una pata, el mínimo IBKR de 2 USD de ida y vuelta exige primas monetarias de al menos 1.334, 572 o 200 USD, respectivamente, antes de tasas. Es un piso calculado con el mínimo de una orden por lado. Dos comisiones de 2 USD de Saxo Classic elevan esas primas a 2.667, 1.143 o 400 USD. Para Alpaca, solo el cargo OCC de 0,025 USD por lado, si aplica, exige 33,34, 14,29 o 5 USD de prima. A eso se añaden cargos regulatorios y de mercado, más spread en todos los casos. En futuros, si se presupuesta un máximo del 10 % del riesgo para comisión, el stop monetario bruto ha de ser al menos 18 EUR en Mini IBEX IBKR Fixed o 60 EUR en un contrato EUR Saxo Classic. Añadir los ticks de fricción y redondear a múltiplos de tick. En perpetuos Kraken, al 0,10 % de comisión taker por vuelta, el stop ha de estar a una distancia de al menos 1,00 % del nocional para mantener la comisión en ese 10 % del riesgo, antes de otros costes.

### Acierto y riesgo/recompensa

Si una pérdida bruta típica es `R`, la ganancia bruta objetivo es `r × R` y el mismo coste de ida y vuelta `C` se aplica a ambos resultados, el acierto de equilibrio es `(1 + C/R) / (1 + r)`. A un acierto `p`, el ratio bruto de equilibrio es `r = (1 + C/R)/p - 1`. En datos reales los costes de una salida por stop y una salida pasiva suelen ser distintos. Usar entonces `p_equilibrio = (R + coste_pérdida)/(r × R - coste_ganancia + R + coste_pérdida)` cuando la ganancia neta sea positiva.

Para un stop bruto del 0,50 % y un objetivo bruto del 1,00 % (2R), a modo de sensibilidad:

| Coste por vuelta | Coste en R | Acierto de equilibrio con objetivo 2R | Objetivo bruto de equilibrio con 50 % de acierto |
| ---: | ---: | ---: | ---: |
| 0,10 % | 0,20R | 40,0 % | 1,4R |
| 0,25 % | 0,50R | 50,0 % | 2,0R |
| 0,50 % | 1,00R | 66,7 % | 3,0R |
| 0,80 % | 1,60R | 86,7 % | 4,2R |
| 1,60 % | 3,20R | Inviable con objetivo 2R | 7,4R |

El volumen máximo de una posición sale del riesgo permitido, contemplando stop, costes de salida y deslizamiento adverso. Solo se puede ejecutar una estrategia dentro de la intersección entre ese máximo, el mínimo económico, el lote permitido y la liquidez. La búsqueda de un tramo de comisiones por sí sola no justifica subir la rotación o el riesgo.

## Aplicación a investigación y producción

1. **Acciones, ETF y derivados listados.** Priorizar la validación económica en IBKR y usar Saxo Francia como comparación por ISIN y contrato. Para una estrategia exclusivamente estadounidense, incluir Alpaca si confirma la cuenta y el producto. Comparar con el mismo feed o medir la diferencia de cobertura y latencia.
2. **Cripto.** Calibrar con el libro de cada venue. Evaluar Kraken en estrategias que toleren la fricción de su tramo inicial y comparar Alpaca o IBKR donde exista acceso. Para una orden pasiva, simular probabilidad de ejecución, cola, fills parciales, posible selección adversa y salida taker. Separar resultados de spot y derivados.
3. **Costes reproducibles.** Versionar entidad y región, programa, instrumento, moneda, venue, routing, vigencia, redondeo, tramo y ventana de actividad. Aplicar mínimos y topes a la unidad facturada. Reconstruir el volumen elegible solo con operaciones que ya ocurrieron en la simulación y mantener separadas cuotas fijas, financiación, impuestos y P&L de mercado.
4. **Comparación de estrategias.** Mostrar movimiento de equilibrio, coste por vuelta en puntos básicos y en R, beneficio neto, drawdown neto, rotación, coste por componente y sensibilidad por liquidez. Probar escenarios base y adverso con los mismos datos y ventanas, y reservar la evaluación final fuera de la optimización.
5. **Antes de seleccionar un adaptador.** Conseguir coste previo y permiso para una muestra de instrumentos por país, validar qué tasas incluye paper y contrastar con extractos autorizados cuando existan. Mantener extractos, credenciales, saldos y documentación de cuenta fuera del repositorio público.
