var ImagunetZabbixAI = {
    params: {},

    required: [
        'zabbix_url',
        'zabbix_token',
        'ollama_url',
        'ollama_model',
        'event_id',
        'event_name',
        'event_severity',
        'host_name'
    ],

    setParams: function (value) {
        try {
            ImagunetZabbixAI.params = JSON.parse(value);
        }
        catch (error) {
            throw 'Cannot parse media type parameters as JSON: ' + error;
        }

        ImagunetZabbixAI.required.forEach(function (field) {
            if (ImagunetZabbixAI.params[field] === undefined || ImagunetZabbixAI.params[field] === '') {
                throw 'Missing required parameter: ' + field;
            }
        });

        ImagunetZabbixAI.params.ollama_url = ImagunetZabbixAI.params.ollama_url.replace(/\/+$/, '');
        ImagunetZabbixAI.params.zabbix_url = ImagunetZabbixAI.params.zabbix_url.replace(/\/+$/, '');
        ImagunetZabbixAI.params.max_ack_chars = parseInt(ImagunetZabbixAI.params.max_ack_chars || '3500', 10);

        if (isNaN(ImagunetZabbixAI.params.max_ack_chars) || ImagunetZabbixAI.params.max_ack_chars < 500) {
            ImagunetZabbixAI.params.max_ack_chars = 3500;
        }
    },

    request: function (url, payload, headers) {
        var request = new HttpRequest();

        headers = headers || {};
        Object.keys(headers).forEach(function (header) {
            request.addHeader(header + ': ' + headers[header]);
        });

        var response = request.post(url, JSON.stringify(payload));
        var status = request.getStatus();

        if (status < 200 || status >= 300) {
            throw 'HTTP ' + status + ' from ' + url + ': ' + response;
        }

        try {
            return JSON.parse(response);
        }
        catch (error) {
            throw 'Invalid JSON from ' + url + ': ' + error + '; response=' + response;
        }
    },

    buildPrompt: function () {
        return [
            'Eres un asistente SRE especializado en Zabbix.',
            'Responde en espanol, con tono operativo, breve y util para un ACK de incidente.',
            'No inventes datos que no esten presentes. Si falta contexto, dilo.',
            '',
            'Alerta:',
            '- Event ID: ' + ImagunetZabbixAI.params.event_id,
            '- Evento: ' + ImagunetZabbixAI.params.event_name,
            '- Severidad: ' + ImagunetZabbixAI.params.event_severity,
            '- Host: ' + ImagunetZabbixAI.params.host_name,
            '- Operational data: ' + (ImagunetZabbixAI.params.event_opdata || 'N/D'),
            '- Trigger description: ' + (ImagunetZabbixAI.params.trigger_description || 'N/D'),
            '- Tags: ' + (ImagunetZabbixAI.params.event_tags || 'N/D'),
            '',
            'Devuelve exactamente estas secciones:',
            '1. Que puede estar sucediendo',
            '2. Pasos de diagnostico',
            '3. Posible solucion',
            '4. Riesgo si se ignora'
        ].join('\n');
    },

    analyzeWithOllama: function () {
        var response = ImagunetZabbixAI.request(
            ImagunetZabbixAI.params.ollama_url + '/api/generate',
            {
                model: ImagunetZabbixAI.params.ollama_model,
                prompt: ImagunetZabbixAI.buildPrompt(),
                stream: false,
                options: {
                    temperature: parseFloat(ImagunetZabbixAI.params.temperature || '0.2'),
                    num_predict: parseInt(ImagunetZabbixAI.params.num_predict || '450', 10)
                }
            },
            {'Content-Type': 'application/json'}
        );

        if (!response.response) {
            throw 'Ollama response did not include "response" field.';
        }

        return response.response.trim();
    },

    acknowledgeEvent: function (analysis) {
        var message = [
            '[Imagunet IA local - Ollama / ' + ImagunetZabbixAI.params.ollama_model + ']',
            analysis
        ].join('\n\n');

        if (message.length > ImagunetZabbixAI.params.max_ack_chars) {
            message = message.substring(0, ImagunetZabbixAI.params.max_ack_chars - 30) + '\n\n[recortado]';
        }

        return ImagunetZabbixAI.request(
            ImagunetZabbixAI.params.zabbix_url + '/api_jsonrpc.php',
            {
                jsonrpc: '2.0',
                method: 'event.acknowledge',
                params: {
                    eventids: [ImagunetZabbixAI.params.event_id],
                    action: 6,
                    message: message
                },
                id: 1
            },
            {
                'Content-Type': 'application/json-rpc',
                'Authorization': 'Bearer ' + ImagunetZabbixAI.params.zabbix_token
            }
        );
    },

    run: function (value) {
        ImagunetZabbixAI.setParams(value);

        Zabbix.log(4, '[Imagunet Zabbix AI] analyzing event ' + ImagunetZabbixAI.params.event_id);
        var analysis = ImagunetZabbixAI.analyzeWithOllama();
        var ack = ImagunetZabbixAI.acknowledgeEvent(analysis);

        if (!ack.result || !ack.result.eventids) {
            throw 'Unexpected event.acknowledge response: ' + JSON.stringify(ack);
        }

        return 'ACK created for event ' + ImagunetZabbixAI.params.event_id;
    }
};

try {
    return ImagunetZabbixAI.run(value);
}
catch (error) {
    Zabbix.log(3, '[Imagunet Zabbix AI] failed: ' + error);
    throw error;
}
